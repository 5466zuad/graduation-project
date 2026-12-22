# PLC 程序设计（TIA Portal V17，S7-1200）

> ✅ **完整程序已经完成**：`PLC程序\GardenIrrigation.scl`（可以直接导入）。导入、仿真和测试步骤见 `08_PLC程序说明_导入与测试.md`。本文件保留设计思路，具体以完整程序为准（例如轮灌已改为"缺水量最大优先"，另外增加了超时休息、换区重叠和 PlantSim 仿真模型）。

## 一、程序结构

| 块 | 语言 | 功能 |
| --- | --- | --- |
| OB100 Startup | SCL | 上电初始化默认参数（只在参数为 0 时写入）|
| OB1 Main | LAD | 依次调用各 FB/FC |
| FC1 AI_Scale | SCL | 模拟量转换（0~27648 → 工程量）+ 断线判断 |
| FB1 Safety | LAD | 急停、过载、缺水、压力、反馈超时联锁，生成报警字 |
| FB2 ModeCtrl | LAD | 启停、手/自动/定时模式 |
| FB3 ZoneCtrl | SCL | 滞环判断 + 轮灌调度 + 单区超时 + 降雨/高温补偿 |
| FB4 Output | LAD | 开阀→延时→启泵；停泵→延时→关阀；输出到 Q 点 |
| FB5 Statistic | SCL | 运行时间、浇灌次数累计 |
| DB1 HMI_DB | 非优化 | 与组态王交换（见 04 文件）|

## 二、控制流程

```
上电 → 初始化 → 安全检查 ─故障→ 停泵关阀、报警、等待复位
            │正常
         模式判断
   ┌────────┼─────────┐
  手动     自动       定时
 上位机   滞环+轮灌   到点后按自动逻辑浇灌一轮
 直接控制    │
      降雨？─是→ 禁止浇灌
         │否
   高温？ 是→ 下限 + 补偿量
         │
   扫描 1~3 区：湿度 < 下限 → 请求浇灌
         │
   当前无浇灌区 → 选请求中编号最小的区
         │
   浇灌中：湿度 > 上限 或 超过最长时间 → 结束本区，切下一区
         │
   开阀 → 延时 2s → 启泵；结束时停泵 → 延时 2s → 关阀
```

## 三、核心 SCL 参考代码

### FC1 AI_Scale
```pascal
FUNCTION "AI_Scale" : Real
VAR_INPUT
    Raw   : Int;
    LoLim : Real;
    HiLim : Real;
END_VAR
VAR_OUTPUT
    Broken : Bool;   // 断线：4-20mA 时 Raw < 0（低于 4mA 较多）
END_VAR
BEGIN
    #Broken := #Raw < -500;
    IF #Raw < 0 THEN
        #Raw := 0;
    ELSIF #Raw > 27648 THEN
        #Raw := 27648;
    END_IF;
    #AI_Scale := #LoLim + (INT_TO_REAL(#Raw) / 27648.0) * (#HiLim - #LoLim);
END_FUNCTION
```
（也可以直接用系统指令 `NORM_X` + `SCALE_X`，论文里两种写法都可以介绍。）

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

### FB4 顺序启停要点（LAD 实现）
- 有浇灌区 → 对应阀 Q0.x 置 1 → TON 2s → Q0.0 水泵置 1；
- 停止请求 → Q0.0 复位 → TOF 2s 后关阀；
- 水泵输出 3s 后 I0.7 仍无反馈 → 报"启动无反馈"故障；
- 水泵运行 5s 后压力 < 0.05MPa → 干转故障；压力 > 0.8MPa → 超压故障；
- 水泵两次启动间隔 ≥ 60s（防频繁启停，用 TOF 实现）。

## 四、PLCSIM 仿真步骤
1. 硬件组态：CPU 1214C DC/DC/DC（V4.x，固件以实验室实物为准）+ SM1231 AI4；
2. 编译 → 开始仿真 → 下载到 PLCSIM；
3. 在 PLCSIM 项目视图建 SIM 表，强制 IW96 等模拟量（例如湿度 30% ≈ 8294，70% ≈ 19354）；
4. 依次测试：自动启动 → 1 区浇灌 → 湿度升高到上限后切换 → 下雨 → 急停 → 复位；
5. 每项测试截图，写进论文第 6 章"系统调试"。
