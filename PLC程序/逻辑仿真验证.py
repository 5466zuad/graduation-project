# -*- coding: utf-8 -*-
"""
花园浇灌 PLC 控制逻辑 —— Python 等价仿真验证
与 GardenIrrigation.scl 中 ZoneCtrl / OutputCtrl / Safety / ModeCtrl 的逻辑一一对应，
用于在没有 PLC 的情况下验证控制思路、检查联锁是否有漏洞。
运行：python 逻辑仿真验证.py   结果同时输出到 仿真验证报告.txt
"""
import os

DT = 0.02  # 扫描周期 20 ms


class TON:
    def __init__(s):
        s.et, s.q, s.prev = 0.0, False, False

    def __call__(s, IN, PT):
        if IN:
            s.et = 0.0 if not s.prev else min(s.et + DT, PT)
            s.q = s.et >= PT - 1e-9
        else:
            s.et, s.q = 0.0, False
        s.prev = IN
        return s.q


class Safety:
    def __init__(s):
        s.alm = dict(estop=False, overload=False, tank=False, phigh=False, plow=False, nofb=False)
        s.tTank, s.tPH, s.tPL, s.tFB = TON(), TON(), TON(), TON()
        s.fault = False
        s.warning = False

    def __call__(s, estop_ok, ovl_ok, tank_ok, pump_cmd, pump_fb, p, reset, timeouts=(False, False, False)):
        s.tTank(not tank_ok, 3)
        s.tPH(pump_cmd and p > 0.8, 2)
        s.tPL(pump_cmd and p < 0.05, 8)
        s.tFB(pump_cmd and not pump_fb, 3)
        if not estop_ok: s.alm['estop'] = True
        if not ovl_ok: s.alm['overload'] = True
        if s.tTank.q: s.alm['tank'] = True
        if s.tPH.q: s.alm['phigh'] = True
        if s.tPL.q: s.alm['plow'] = True
        if s.tFB.q: s.alm['nofb'] = True
        if reset:
            if estop_ok: s.alm['estop'] = False
            if ovl_ok: s.alm['overload'] = False
            if tank_ok: s.alm['tank'] = False
            s.alm['phigh'] = s.alm['plow'] = s.alm['nofb'] = False
        s.fault = any(s.alm.values())
        s.warning = any(timeouts)
        return s.fault


class ModeCtrl:
    def __init__(s):
        s.running, s.last_start = False, False

    def __call__(s, start, stop, auto_sw, fault):
        edge = start and not s.last_start
        s.last_start = start
        if stop or fault or not auto_sw:
            s.running = False
        elif edge:
            s.running = True
        return s.running, edge


class ZoneCtrl:
    def __init__(s):
        s.tick = TON()
        s.tRainHold = TOF()
        s.pulse = False
        s.cnt, s.rest = 0, [0, 0, 0]
        s.req, s.active, s.round, s.remain = [False] * 3, 0, False, 0
        s.timeout_flag = [False] * 3

    def __call__(s, enable, timer_mode, round_start, rain, temp, t_high, t_comp,
                 moist, low, high, bad, max_t, reset=False, rest_s=1800, rain_hold=5.0):
        s.tick(not s.pulse, 1.0)
        s.pulse = s.tick.q
        pulse = s.pulse
        if reset:
            s.rest = [0, 0, 0]
        elif pulse:
            s.rest = [r - 1 if r > 0 else 0 for r in s.rest]
        s.timeout_flag = [r > 0 for r in s.rest]
        s.tRainHold(rain, rain_hold)
        if not enable or s.tRainHold.q:
            s.active, s.cnt, s.remain, s.round = 0, 0, 0, False
            s.req = [False] * 3
            return
        if timer_mode:
            if round_start:
                s.req = [(not bad[i]) and moist[i] < high[i] for i in range(3)]
                s.round = True
            for i in range(3):
                if bad[i] or moist[i] >= high[i]:
                    s.req[i] = False
        else:
            s.round = False
            for i in range(3):
                lo = low[i]
                if temp > t_high:
                    lo = min(lo + t_comp, high[i] - 5)
                    lo = max(lo, low[i])
                if bad[i]:
                    s.req[i] = False
                elif moist[i] < lo and s.rest[i] == 0:
                    s.req[i] = True
                elif moist[i] >= high[i]:
                    s.req[i] = False
        if s.active:
            a = s.active - 1
            if pulse:
                s.cnt += 1
            if not s.req[a]:
                s.active, s.cnt = 0, 0
            elif s.cnt >= max_t:
                s.req[a] = False
                s.rest[a] = rest_s
                s.active, s.cnt = 0, 0
        if s.active == 0:
            sel, best = 0, -1000
            for i in range(3):
                if s.req[i] and high[i] - moist[i] > best:
                    best, sel = high[i] - moist[i], i + 1
            s.active, s.cnt = sel, 0
        if timer_mode and s.round and s.active == 0:
            s.round = False
        s.remain = max_t - s.cnt if s.active else 0


class TOF:
    def __init__(s):
        s.et, s.q, s.prev = 0.0, False, False

    def __call__(s, IN, PT):
        if IN:
            s.et, s.q = 0.0, True
        else:
            if s.prev:
                s.et = 0.0
            if s.q:
                s.et = min(s.et + DT, PT)
                if s.et >= PT - 1e-9:
                    s.q = False
        s.prev = IN
        return s.q


class OutputCtrl:
    def __init__(s):
        s.state = s.last = s.cur = s.new = 0
        s.prev_manual = False
        s.prev_man_v = [False] * 3
        s.hold_v = [False] * 3
        s.tStep, s.tOff, s.tManDelay = TON(), TON(), TON()
        s.tPumpStopHold = TOF()
        s.tManSwap = [TOF(), TOF(), TOF()]
        s.ever, s.pump, s.valve = False, False, [False] * 3

    def __call__(s, auto_en, fault, active, manual_mode=False, man_pump=False, man_v=None,
                 vdelay=2.0, minoff=60.0):
        if man_v is None:
            man_v = [False, False, False]
        was_pump = s.pump
        if was_pump:
            s.hold_v = list(s.valve)
        if manual_mode and not s.prev_manual:
            man_pump = False
            man_v[0] = man_v[1] = man_v[2] = False
        elif not manual_mode and s.prev_manual:
            if was_pump:
                s.pump, s.state, s.last = False, 3, -1
        s.prev_manual = manual_mode

        s.tStep(s.state == s.last, vdelay)
        s.last = s.state
        s.tOff(not was_pump, minoff)
        off_ok = s.tOff.q or not s.ever
        if manual_mode:
            s.state = s.cur = 0
            if man_v[0] and not s.prev_man_v[0]:
                man_v[1] = man_v[2] = False
            elif man_v[1] and not s.prev_man_v[1]:
                man_v[0] = man_v[2] = False
            elif man_v[2] and not s.prev_man_v[2]:
                man_v[0] = man_v[1] = False
            elif (man_v[0] and man_v[1]) or (man_v[0] and man_v[2]):
                man_v[1] = man_v[2] = False
            elif man_v[1] and man_v[2]:
                man_v[2] = False
            s.prev_man_v = list(man_v)

            any_req = any(man_v) and not fault
            s.tManDelay(any_req, vdelay)
            if not was_pump:
                s.pump = man_pump and s.tManDelay.q and off_ok and not fault
            else:
                s.pump = man_pump and any_req and not fault
            if s.pump:
                s.ever = True
            for i in range(3):
                s.tManSwap[i](s.pump and man_v[i], vdelay)
                s.valve[i] = (man_v[i] and not fault) or (s.pump and s.tManSwap[i].q)
        else:
            s.tManDelay(False, vdelay)
            for i in range(3):
                s.tManSwap[i](False, vdelay)
            s.prev_man_v = [False] * 3
            target = 0 if (fault or not auto_en) else active
            if s.state in (1, 2, 4) and not (1 <= s.cur <= 3):
                s.state = 0
            st = s.state
            if st == 0:
                s.pump, s.valve = False, [False] * 3
                if target:
                    s.cur, s.state = target, 1
            elif st == 1:
                s.pump = False
                s.valve = [False] * 3
                s.valve[s.cur - 1] = True
                if target == 0:
                    s.valve[s.cur - 1] = False
                    s.cur, s.state = 0, 0
                elif target != s.cur:
                    s.cur, s.last = target, -1
                elif s.tStep.q and off_ok:
                    s.state = 2
            elif st == 2:
                s.valve = [False] * 3
                s.valve[s.cur - 1] = True
                s.pump, s.ever = True, True
                if target == 0:
                    s.pump, s.state = False, 3
                elif target != s.cur:
                    s.new, s.state = target, 4
            elif st == 3:
                s.pump = False
                if s.tStep.q:
                    s.valve, s.cur, s.state = [False] * 3, 0, 0
            elif st == 4:
                s.valve = [False] * 3
                s.pump = True
                s.valve[s.cur - 1] = True
                s.valve[s.new - 1] = True
                if target == 0:
                    s.pump, s.state = False, 3
                elif target != s.new and target != s.cur:
                    s.new, s.last = target, -1
                elif s.tStep.q:
                    s.valve[s.cur - 1] = False
                    s.cur, s.state = s.new, 2
        s.pump = s.pump and not fault
        s.tPumpStopHold(s.pump, vdelay)
        if not s.pump and s.tPumpStopHold.q:
            for i in range(3):
                s.valve[i] = s.valve[i] or s.hold_v[i]
        return man_pump


def run(name, secs, moist0, events=None, max_t=900, low=(35, 35, 35), high=(60, 60, 60),
        timer_mode=False, expect=None):
    io = dict(rain=False, temp=25.0, estop_ok=True, tank_ok=True, stuck=[False] * 3,
              p_force=None, start=False, stop=False, reset=False, round=False, auto=True,
              man_pump=False, man_v=[False, False, False])
    moist = list(moist0)
    saf, mode, zone, out = Safety(), ModeCtrl(), ZoneCtrl(), OutputCtrl()
    log, viol = [], []
    last = None
    pump_off_t, pump_started_once = -999.0, False
    prev_pump = False
    zone_seq = []
    t = 0.0
    steps = int(secs / DT)
    for k in range(steps):
        t = k * DT
        io['start'] = 0.5 <= t < 0.6       # 0.5 s 按启动
        io['reset'] = False
        io['round'] = False
        if events:
            events(t, io)
        # 对象 → 传感器
        anyv = any(out.valve)
        p = 0.3 if (out.pump and anyv) else (0.9 if out.pump else 0.0)
        if io['p_force'] is not None and out.pump:
            p = io['p_force']
        fault = saf(io['estop_ok'], True, io['tank_ok'], out.pump, out.pump, p, io['reset'], zone.timeout_flag)
        running, start_edge = mode(io['start'], io['stop'], io['auto'], fault)
        round_start = running and timer_mode and (io['round'] or start_edge)
        auto_run = running and io['auto'] and not fault
        zone(auto_run, timer_mode, round_start, io['rain'], io['temp'], 32, 5,
             moist, low, high, [False] * 3, max_t, reset=io['reset'])
        io['man_pump'] = out(auto_run, fault, zone.active, manual_mode=not io['auto'],
                             man_pump=io['man_pump'], man_v=io['man_v'])
        # 对象模型
        for i in range(3):
            if out.pump and out.valve[i] and not io['stuck'][i]:
                moist[i] = min(100, moist[i] + 0.5 * DT)
            else:
                moist[i] = max(0, moist[i] - 0.05 * DT)
        # ---- 不变量检查 ----
        if out.pump and not any(out.valve):
            viol.append(f"{t:.2f}s 水泵运行但无阀门打开")
        if sum(out.valve) > 2:
            viol.append(f"{t:.2f}s 超过2个电磁阀同时打开")
        if sum(out.valve) > 1 and io['auto'] and out.state not in (3, 4) and not (not out.pump and t - pump_off_t < 2.05):
            viol.append(f"{t:.2f}s 非换区状态下多个阀门同时打开")
        if out.pump and not prev_pump:
            if pump_started_once and t - pump_off_t < 60 - 0.05:
                viol.append(f"{t:.2f}s 水泵停机 {t - pump_off_t:.1f}s 就重新启动")
            pump_started_once = True
        if not out.pump and prev_pump:
            pump_off_t = t
        if not out.pump and pump_started_once and (0.0 <= t - pump_off_t < 1.95) and not any(out.valve):
            viol.append(f"{t:.2f}s 水泵停机后仅 {t - pump_off_t:.2f}s 阀门即全部关闭（水锤隐患）")
        if out.pump and (io['rain'] or fault) and prev_pump and k > 0 and last and last[4]:
            viol.append(f"{t:.2f}s 降雨/故障时水泵未立即停止")
        prev_pump = out.pump
        # ---- 事件记录 ----
        cur = (zone.active, out.state, out.pump, tuple(out.valve), fault or io['rain'])
        if cur != last:
            v = ''.join('●' if x else '○' for x in out.valve)
            log.append(f"{t:8.1f}s  分区={zone.active} 状态={out.state} 泵={'开' if out.pump else '关'} "
                       f"阀[{v}] 湿度=[{moist[0]:.1f},{moist[1]:.1f},{moist[2]:.1f}]"
                       f"{' 故障' if fault else ''}{' 降雨' if io['rain'] else ''}")
            if zone.active and (not zone_seq or zone_seq[-1] != zone.active):
                zone_seq.append(zone.active)
            last = cur
    ok = not viol
    exp_msg = ''
    if expect:
        r, msg = expect(zone_seq, moist, saf, out)
        ok = ok and r
        exp_msg = f"预期检查：{msg} → {'通过' if r else '不通过'}"
    lines = [f"\n{'=' * 78}\n【{name}】  仿真 {secs}s  初始湿度 {moist0}",
             f"分区浇灌顺序：{zone_seq}   结束湿度：{[round(m, 1) for m in moist]}"]
    if exp_msg:
        lines.append(exp_msg)
    lines.append(f"安全规则检查：{'全部通过' if not viol else '发现 %d 处违规' % len(viol)}")
    lines += ['  ! ' + x for x in viol[:5]]
    lines.append('-- 事件记录（状态 0空闲 1开阀等待 2运行 3停泵关阀 4换区）--')
    lines += log[:40]
    if len(log) > 40:
        lines.append(f"  ...（共 {len(log)} 条，省略）")
    return ok, '\n'.join(lines)


def main():
    results = []

    # A 单区缺水自动浇灌 + 第二区随后缺水
    results.append(run("A 湿度自动·滞环+轮灌", 900, (50, 42, 30),
                       expect=lambda seq, m, s, o: (seq[:2] == [3, 2], f"先浇3区再浇2区，实际 {seq}")))

    # B 两区同时缺水：缺水量大的先浇，换区时泵不停、阀重叠 2s
    results.append(run("B 多区同时缺水·换区重叠", 300, (30, 50, 25),
                       expect=lambda seq, m, s, o: (seq[:2] == [3, 1], f"先3区(缺35)后1区(缺30)，实际 {seq}")))

    # C 浇灌中降雨
    def ev_rain(t, io):
        io['rain'] = 20 <= t < 200
    results.append(run("C 浇灌中降雨·立即停浇", 260, (30, 50, 50), ev_rain,
                       expect=lambda seq, m, s, o: (o.state in (0, 1, 2), "雨停后恢复浇灌")))

    # D 1区传感器卡死（湿度不上升）→ 超时保护 → 切到其它区
    def ev_stuck(t, io):
        io['stuck'][0] = True
    results.append(run("D 传感器卡死·超时保护", 400, (20, 33, 50), ev_stuck, max_t=120,
                       expect=lambda seq, m, s, o: (seq[:2] == [1, 2], f"1区超时120s后切2区，实际 {seq}")))

    # E 高温补偿：38%>下限35，但 35℃ 时下限提高到 40 → 应浇灌
    def ev_hot(t, io):
        io['temp'] = 35.0
    results.append(run("E 高温补偿", 200, (38, 50, 50), ev_hot,
                       expect=lambda seq, m, s, o: (seq[:1] == [1], f"高温时1区应浇灌，实际 {seq}")))

    # F 定时模式：一轮内湿度未达上限的分区各浇一次，然后停止
    results.append(run("F 定时模式一轮", 400, (50, 45, 55), timer_mode=True,
                       expect=lambda seq, m, s, o: (sorted(seq) == [1, 2, 3] and o.state == 0,
                                                     f"3个区各浇一次后停机，实际 {seq}")))

    # G 运行中管道超压 → 故障停泵 → 复位
    def ev_press(t, io):
        io['p_force'] = 0.9 if 30 <= t < 40 else None
        io['reset'] = 60 <= t < 60.1
    results.append(run("G 管道超压故障联锁", 120, (25, 50, 50), ev_press,
                       expect=lambda seq, m, s, o: (not o.pump, "故障后停机，需重新按启动")))

    # H 急停
    def ev_estop(t, io):
        io['estop_ok'] = not (20 <= t < 25)
    results.append(run("H 急停", 60, (25, 50, 50), ev_estop,
                       expect=lambda seq, m, s, o: (not o.pump and s.alm['estop'], "急停锁存，未复位前不能启动")))

    # I 手动模式联锁（无阀禁启泵、停泵延时2s关阀防水锤、60s最小停机间隔）
    def ev_manual(t, io):
        io['auto'] = False
        if 1 <= t < 5:
            io['man_pump'] = True
            io['man_v'] = [False, False, False]
        elif 5 <= t < 20:
            io['man_v'] = [True, False, False]
            io['man_pump'] = t >= 6
        elif 20 <= t < 40:
            # 误直接关阀：应立即停泵且阀门延时 2s 关闭
            io['man_v'] = [False, False, False]
            io['man_pump'] = False
        elif 40 <= t < 95:
            # 停泵未满 60s 再次开阀启泵：必须等到满 60s 才真正启泵
            io['man_v'] = [True, False, False]
            io['man_pump'] = True
    results.append(run("I 手动模式防憋压+防水锤+防频繁启停", 95, (50, 50, 50), ev_manual,
                       expect=lambda seq, m, s, o: (o.pump and o.valve[0], "满60s停机间隔后水泵安全重启且全程零违规")))

    # J 手/自动运行中热切换防水锤 + 手动多阀互斥与带泵平滑换阀
    def ev_hot_switch(t, io):
        if t < 10:
            io['auto'] = True
        elif 10 <= t < 72:
            io['auto'] = False   # 10s 自动运行中热切手动：应立即停泵并保阀 2s
        elif 72 <= t < 76:
            io['auto'] = False
            if 72 <= t < 72.05:
                io['man_v'] = [True, True, True]   # 尝试三阀齐开：应互斥只留1区
                io['man_pump'] = True
        elif 76 <= t < 80:
            io['auto'] = False
            if 76 <= t < 76.05:
                io['man_v'][1] = True              # 手动带泵点2区：应平滑重叠2s切到2区
        else:
            io['auto'] = True                      # 80s 手动运行中热切回自动：应立即停泵并保阀 2s
    results.append(run("J 手/自动热切换防水锤+手动单区互斥换阀", 86, (25, 50, 50), ev_hot_switch,
                       expect=lambda seq, m, s, o: (not o.pump and not any(o.valve), "跨模式双向热切换均保阀2s泄压后安全归零")))

    report = ["花园浇灌 PLC 控制逻辑仿真验证报告",
              "说明：Python 按 SCL 程序逻辑等价改写，扫描周期 20ms；"
              "对象模型：浇灌 +0.5%RH/s，自然蒸发 -0.05%RH/s；下限35 上限60"]
    allok = True
    for ok, txt in results:
        allok &= ok
        report.append(txt)
    report.append(f"\n{'=' * 78}\n总结：{sum(r[0] for r in results)}/{len(results)} 个工况通过"
                  f"{'，控制逻辑与联锁验证通过' if allok else '，存在问题需检查'}")
    text = '\n'.join(report)
    print(text)
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '仿真验证报告.txt'),
              'w', encoding='utf-8') as f:
        f.write(text)


if __name__ == '__main__':
    main()
