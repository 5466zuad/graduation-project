# PLC 程序设计（TIA Portal V17，S7-1200）

> ✅ **完整程序已定稿并通过 10/10 工况自动化验证**：`PLC程序\GardenIrrigation.scl`（可直接导入 TIA Portal V17）。本文档与最终 SCL 代码完全同步，可直接作为论文第 4 章“PLC 控制软件设计”素材。导入与测试步骤详见 `08_PLC程序说明_导入与测试.md`。

## 一、程序结构（全模块化 SCL 架构）

| 块 | 语言 | 功能 |
| --- | --- | --- |
| OB100 Startup | SCL | 上电清除瞬态上位机命令与手动开关，执行参数限幅校验 |
| OB1 Main | SCL | 主循环调度：参数限幅 → 采集与一阶滤波/仿真 → 联锁 → 模式 → 轮灌算法 → 顺序输出 → 统计 → 刷新 HMI_DB |
| FC1 AI_Scale | SCL | 模拟量线性标定（0~27648 → 工程量）+ 4-20mA 活零点断线/上溢诊断（`<-691` 或 `>32511`） |
| FC2 ParamCheck | SCL | 设定参数在线限幅（保证滞环回差 ≥ 5%RH、时间与温度阈值合法） |
| FB1 Safety | SCL | 急停、过载、缺水、超压、干转（8s）、无反馈（3s）故障锁存与复位；湿度/温度断线及 1~3 区浇灌超时警告（`bit6~10`） |
| FB2 ModeCtrl | SCL | 停止优先的启保停控制、手/自动切换退出、读取 CPU 本地时钟每日定时触发 |
| FB3 ZoneCtrl | SCL | 滞环比较 + 高温限幅补偿 + **降雨快停慢复防抖（5s）** + **缺水量最大优先轮灌** + 单区超时强制休息 30min（支持检修复位） |
| FB4 OutputCtrl | SCL | 5 状态顺序状态机 + **跨模式通用停泵 2s 保阀泄压防水锤** + 手动单区电磁阀后按优先互斥与 60s 最小停机间隔 |
| FB5 Statistic | SCL | 水泵累计运行秒数、各分区浇灌次数统计（掉电保持） |
| FB6 PlantSim | SCL | 内置被控对象仿真模型（`Sim_Mode=1` 时模拟土壤蒸发/湿润动态与管网水压） |
| FB7 AI_Filter | SCL | 5 路模拟量一阶惯性低通数字滤波（抑制水泵启停水压脉动与现场工频纹波，切回实测无滞后对齐） |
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

### FB7 AI_Filter（一阶惯性低通数字滤波）
为抑制水泵启停瞬间的管网水压高频脉动及户外长距离电缆引入的工频纹波，对标定后的工程量实施一阶低通数字滤波：
$$Y(k) = \alpha \cdot X(k) + (1 - \alpha) \cdot Y(k-1)$$
其中温湿度慢变信号取滤波系数 $\alpha = 0.20$，管道压力信号取 $\alpha = 0.35$；首次上电或从仿真模式切换回实测模式的首个周期自动令 $Y(0) = X(0)$，兼顾平滑抗噪与无初值滞后。

### FB3 ZoneCtrl（滞环 + 高温限幅补偿 + 降雨防抖 + 缺水量最大优先轮灌 + 超时休眠）
```pascal
FUNCTION_BLOCK "ZoneCtrl"
// 核心控制片段（完整声明见 GardenIrrigation.scl）
BEGIN
    // 1. 1s 安全脉冲时基（静态变量 #Pulse 中转，规避 S7-1200 TON 异步刷新自锁陷阱）
    #tTick(IN := NOT #Pulse, PT := T#1S);
    #Pulse := #tTick.Q;

    IF #Reset THEN
        FOR #i := 1 TO 3 DO #RestCnt[#i] := 0; END_FOR;   // 检修后手动解除超时休眠
    ELSIF #Pulse THEN
        FOR #i := 1 TO 3 DO
            IF #RestCnt[#i] > 0 THEN #RestCnt[#i] := #RestCnt[#i] - 1; END_IF;
        END_FOR;
    END_IF;
    FOR #i := 1 TO 3 DO #TimeoutFlag[#i] := #RestCnt[#i] > 0; END_FOR;

    // 2. 降雨快停慢复防抖：遇雨 0ms 立即禁浇，雨停稳定满 5s 再恢复（防毛毛雨临界电磁阀抖动）
    #tRainHold(IN := #Rain, PT := #RainHoldTime);
    IF NOT #Enable OR #tRainHold.Q THEN
        #ActiveZone := 0;  #ZoneCnt := 0;  #Remain_s := 0;  #RoundActive := FALSE;
        FOR #i := 1 TO 3 DO #Request[#i] := FALSE; END_FOR;
        RETURN;
    END_IF;

    // 3. 湿度自动模式：滞环比较 + 高温动态补偿（钳位于 上限-5%RH）+ 断线自动屏蔽
    FOR #i := 1 TO 3 DO
        #low := #MoistLow[#i];
        IF #Temp > #TempHigh THEN
            #low := #low + #TempComp;
            IF #low > #MoistHigh[#i] - 5.0 THEN #low := #MoistHigh[#i] - 5.0; END_IF;
        END_IF;
        IF #SensorBad[#i] THEN
            #Request[#i] := FALSE;
        ELSIF (#Moist[#i] < #low) AND (#RestCnt[#i] = 0) THEN
            #Request[#i] := TRUE;
        ELSIF #Moist[#i] >= #MoistHigh[#i] THEN
            #Request[#i] := FALSE;
        END_IF;
    END_FOR;

    // 4. 当前区结束判断（正常达上限 或 超时强制休眠 1800s 并触发 bit8~10 警告）
    IF #ActiveZone <> 0 THEN
        IF #Pulse THEN #ZoneCnt := #ZoneCnt + 1; END_IF;
        IF NOT #Request[#ActiveZone] THEN
            #ActiveZone := 0;  #ZoneCnt := 0;
        ELSIF #ZoneCnt >= #MaxTime_s THEN
            #Request[#ActiveZone] := FALSE;
            #RestCnt[#ActiveZone] := #Rest_s;   // 强制休眠 30min，防止漏水或探头脱落死循环浇水
            #ActiveZone := 0;  #ZoneCnt := 0;
        END_IF;
    END_IF;

    // 5. 轮灌调度：按“缺水量(上限 - 实测湿度)最大优先”动态选区
    IF #ActiveZone = 0 THEN
        #sel := 0;  #best := -1000.0;
        FOR #i := 1 TO 3 DO
            IF #Request[#i] THEN
                #deficit := #MoistHigh[#i] - #Moist[#i];
                IF #deficit > #best THEN
                    #best := #deficit;  #sel := #i;
                END_IF;
            END_IF;
        END_FOR;
        #ActiveZone := #sel;  #ZoneCnt := 0;
    END_IF;
END_FUNCTION_BLOCK
```

### FB4 OutputCtrl 顺序启停与联锁要点（5 状态状态机 + 全工况防水锤）
- **先开阀后启泵**：空闲态收到目标分区 → 先开对应电磁阀 `%Q0.x` → 延时 `2 s` 且距上次停泵满 `60 s` → 置位水泵 `%Q0.0`；
- **平稳换区重叠**：运行中目标分区切换 → 先开新分区阀、水泵不停机 → 重叠 `2 s` 后关闭旧分区阀，既防管网憋压又避免水泵频繁启停；
- **跨模式全工况防水锤**：无论正常停泵、降雨/故障停机、还是在运行中带载拨动 `SA1` 进行**手/自动热切换**，全局 `TOF` 泄压保护均先在 `0 ms` 切断水泵，并强制维持停泵前开启的阀门继续保持 `2 s` 泄压后再关闭，彻底消除任何操作路径下的水锤冲击；
- **手动模式单区互斥与同级保护**：手动模式下对 `Man_Valve1~3` 实施**后按优先单选互斥**（严防三阀齐开导致单泵管网失压及 `24V` 功率支路过流，带泵手动切阀时同样具备 `2 s` 平滑重叠），且同样严格执行开阀满 `2 s` 允许启泵与 `60 s` 最小停机间隔；
- **运行过程压力与反馈监控**：水泵输出 `3 s` 后 `%I0.7` 仍无吸合反馈 → 报“启动无反馈”故障；水泵运行 `8 s` 后压力 `< 0.05 MPa` → 干转缺水保护；压力 `> 0.8 MPa` 持续 `2 s` → 超压停泵保护。

## 四、PLCSIM 仿真步骤
1. 硬件组态：CPU 1214C DC/DC/DC（V4.x，固件以实验室实物为准）+ SM1231 AI4；
2. 编译 → 开始仿真 → 下载到 PLCSIM；
3. 在 PLCSIM 项目视图建 SIM 表，强制 IW96 等模拟量（例如湿度 30% ≈ 8294，70% ≈ 19354）；
4. 依次测试：自动启动 → 1 区浇灌 → 湿度升高到上限后切换 → 下雨 → 急停 → 复位；
5. 每项测试截图，写进论文第 6 章"系统调试"。
