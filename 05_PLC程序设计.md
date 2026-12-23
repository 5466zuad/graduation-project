# PLC 程序设计（TIA Portal V17，S7-1200）

> ✅ **完整程序已定稿并通过 9/9 工况自动化验证**：`PLC程序\GardenIrrigation.scl`（可直接导入 TIA Portal V17）。本文档与最终 SCL 代码完全同步，可直接作为论文第 4 章“PLC 控制软件设计”素材。导入与测试步骤详见 `08_PLC程序说明_导入与测试.md`。

## 一、程序结构（全模块化 SCL 架构）

| 块 | 语言 | 功能 |
| --- | --- | --- |
| OB100 Startup | SCL | 上电清除瞬态上位机命令与手动开关，执行参数限幅校验 |
| OB1 Main | SCL | 主循环调度：参数限幅 → 采集/仿真 → 联锁 → 模式 → 轮灌算法 → 顺序输出 → 统计 → 刷新 HMI_DB |
| FC1 AI_Scale | SCL | 模拟量线性标定（0~27648 → 工程量）+ 4-20mA 活零点断线/上溢诊断（`<-691` 或 `>32511`） |
| FC2 ParamCheck | SCL | 设定参数在线限幅（保证滞环回差 ≥ 5%RH、时间与温度阈值合法） |
| FB1 Safety | SCL | 急停、过载、缺水、超压、干转（8s）、无反馈（3s）故障锁存与复位，湿度/温度断线警告及蜂鸣控制 |
| FB2 ModeCtrl | SCL | 停止优先的启保停控制、手/自动切换退出、读取 CPU 本地时钟每日定时触发 |
| FB3 ZoneCtrl | SCL | 滞环比较 + 高温动态补偿 + 降雨禁浇 + **缺水量最大优先轮灌** + 单区超时强制休息 30min |
| FB4 OutputCtrl | SCL | 5 状态顺序状态机（先开阀 2s 后启泵、换区新阀先开 2s 重叠不停泵、先停泵 2s 后关阀、60s 最小停机间隔；手动模式同享防憋压/防水锤/防频繁启停联锁） |
| FB5 Statistic | SCL | 水泵累计运行秒数、各分区浇灌次数统计（掉电保持） |
| FB6 PlantSim | SCL | 内置被控对象仿真模型（`Sim_Mode=1` 时模拟土壤蒸发/湿润动态与管网水压） |
| DB1 HMI_DB | 非优化(RETAIN) | 与组态王交换数据区（偏移地址与 `04_组态王方案.md` 一一对应，支持掉电保持） |

## 二、控制流程

```
上电 → OB100清命令/限幅 → 安全检查 ─停机故障→ 立即停泵、延时2s关阀泄压、锁存报警等待复位
                           │正常
                        模式判断
          ┌────────────────┼─────────────────┐
         手动             自动              定时
  先开阀满2s且停机≥60s   滞环+动态轮灌    到点触发一轮未达上限分区
  才允启泵；停泵保持2s关阀     │              浇完本轮进入待机值守
                     降雨？─是→ 立即撤销请求（先停泵2s后关阀）
                        │否
                  高温(>32℃)？─是→ 湿度下限 + 补偿量（且 ≤ 上限-5%）
                        │
                  扫描 1~3 区：实测湿度 < 下限 且未在超时休息期 → 置位浇灌请求
                        │
                  当前无浇灌区 → 优先选“缺水量(上限-当前湿度)最大”的请求分区
                        │
                  浇灌中：湿度 ≥ 上限 或 达到单区最长时间(超时休息30min) → 结束本区
                        │
                  若仍有下一请求区：新阀先开 → 水泵保持运行 → 重叠2s后关旧阀（平稳换区）
                  若无请求区：先停水泵 → 延时2s泄压后关阀（防水锤）
```

## 三、核心 SCL 代码片段（论文引用版）

### FC1 AI_Scale（工程量转换与 4-20mA 活零点断线诊断）
```pascal
FUNCTION "AI_Scale" : Real
VAR_INPUT
    Raw        : Int;    // 模拟量原始值 (4-20mA / 0-10V 正常对应 0~27648)
    LoLim      : Real;   // 工程量下限
    HiLim      : Real;   // 工程量上限
    CheckBreak : Bool;   // TRUE=对 4-20mA 通道做活零点断线与上溢检测
END_VAR
VAR_OUTPUT
    Broken     : Bool;   // <3.6mA (Raw<-691) 或断路/上溢 (>32511) 判为传感器故障
END_VAR
VAR_TEMP
    tmp        : Int;
END_VAR
BEGIN
    #Broken := #CheckBreak AND ((#Raw < -691) OR (#Raw > 32511));
    #tmp := #Raw;
    IF #tmp < 0 THEN
        #tmp := 0;
    ELSIF #tmp > 27648 THEN
        #tmp := 27648;
    END_IF;
    #AI_Scale := #LoLim + INT_TO_REAL(#tmp) / 27648.0 * (#HiLim - #LoLim);
END_FUNCTION
```
（注：4.00 mA 对应 `Raw = 0`，可正常测量 `0.0 %RH` 极干状态而不误报断线；论文中亦可同时对比系统指令 `NORM_X` + `SCALE_X`。）

### FB3 ZoneCtrl（滞环 + 轮灌）
```pascal
FUNCTION_BLOCK "ZoneCtrl"
VAR_INPUT
    Enable    : Bool;                  // 自动运行允许（无故障、自动或定时模式）
    Rain      : Bool;
    Temp      : Real;
    TempHigh  : Real;
    TempComp  : Real;
    Moist     : Array[1..3] of Real;
    MoistLow  : Array[1..3] of Real;
    MoistHigh : Array[1..3] of Real;
    MaxTime   : Time;
END_VAR
VAR_OUTPUT
    ActiveZone : Int;                  // 0 = 不浇灌
END_VAR
VAR
    Request  : Array[1..3] of Bool;
    tZone    : TON_TIME;
    i        : Int;
    low      : Real;
END_VAR
BEGIN
    // 1. 联动：降雨或不允许 → 全部停止
    IF NOT #Enable OR #Rain THEN
        #ActiveZone := 0;
        FOR #i := 1 TO 3 DO #Request[#i] := FALSE; END_FOR;
        #tZone(IN := FALSE, PT := #MaxTime);
        RETURN;
    END_IF;

    // 2. 滞环判断（低于下限置位请求，高于上限复位请求）
    FOR #i := 1 TO 3 DO
        #low := #MoistLow[#i];
        IF #Temp > #TempHigh THEN
            #low := #low + #TempComp;     // 高温补偿
        END_IF;
        IF #Moist[#i] < #low THEN
            #Request[#i] := TRUE;
        ELSIF #Moist[#i] > #MoistHigh[#i] THEN
            #Request[#i] := FALSE;
        END_IF;
    END_FOR;

    // 3. 当前区结束条件：达到上限 或 超时
    #tZone(IN := #ActiveZone <> 0, PT := #MaxTime);
    IF #ActiveZone <> 0 THEN
        IF NOT #Request[#ActiveZone] OR #tZone.Q THEN
            #Request[#ActiveZone] := FALSE;   // 超时也清除，轮到下一区
            #ActiveZone := 0;
            #tZone(IN := FALSE, PT := #MaxTime);
        END_IF;
    END_IF;

    // 4. 轮灌调度：选编号最小的请求区
    IF #ActiveZone = 0 THEN
        FOR #i := 1 TO 3 DO
            IF #Request[#i] THEN
                #ActiveZone := #i;
                EXIT;
            END_IF;
        END_FOR;
    END_IF;
END_FUNCTION_BLOCK
```
> 改进点（可写进论文"优化"一节）：超时清除请求后，如果湿度仍低于下限，下一周期会重新请求，形成循环浇灌；可以加"最小停歇时间"或者把调度改成按湿度缺口最大优先。

### FB4 OutputCtrl 顺序启停与联锁要点（5 状态状态机）
- **先开阀后启泵**：空闲态收到目标分区 → 先开对应电磁阀 `%Q0.x` → 延时 `2 s` 且距上次停泵满 `60 s` → 置位水泵 `%Q0.0`；
- **平稳换区重叠**：运行中目标分区切换 → 先开新分区阀、水泵不停机 → 重叠 `2 s` 后关闭旧分区阀，既防管网憋压又避免水泵频繁启停；
- **先停泵后关阀**：浇灌完成、降雨或故障停机 → 立即复位水泵 `%Q0.0` → 保持原阀继续开启 `2 s` 泄压后再关阀，消除水锤冲击；
- **手动模式同级安全保护**：手动模式下无阀开启满 `2 s` 严禁启泵；手动停泵或误关阀时同样自动先停泵、保持阀门延时 `2 s` 后关闭，并严格执行 `60 s` 最小停机间隔；
- **运行过程压力与反馈监控**：水泵输出 `3 s` 后 `%I0.7` 仍无吸合反馈 → 报“启动无反馈”故障；水泵运行 `8 s` 后压力 `< 0.05 MPa` → 干转缺水保护；压力 `> 0.8 MPa` 持续 `2 s` → 超压停泵保护。

## 四、PLCSIM 仿真步骤
1. 硬件组态：CPU 1214C DC/DC/DC（V4.x，固件以实验室实物为准）+ SM1231 AI4；
2. 编译 → 开始仿真 → 下载到 PLCSIM；
3. 在 PLCSIM 项目视图建 SIM 表，强制 IW96 等模拟量（例如湿度 30% ≈ 8294，70% ≈ 19354）；
4. 依次测试：自动启动 → 1 区浇灌 → 湿度升高到上限后切换 → 下雨 → 急停 → 复位；
5. 每项测试截图，写进论文第 6 章"系统调试"。
