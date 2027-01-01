"""The arm behind station 9: four joints driven by torque in MuJoCo, planned so that the hand has the right place and speed at one instant."""
import math

import mujoco as mj
import numpy as np

from .throw import BALL, FROM, G, velocity

BASE, L = np.array([-.35, .62, 0.0]), (.80, .70, .30)       # shoulder, and the three links in metres
SWING, AFTER = .45, .45                                     # seconds of wind-up and of follow-through

XML = f"""<mujoco><compiler angle="radian"/><option gravity="0 -{G} 0" timestep="0.0005" integrator="implicitfast"/>
<default><geom contype="0" conaffinity="0" density="900"/><joint armature="0.05"/></default>
<worldbody><body name="base" pos="{BASE[0]} 0 0"><geom type="cylinder" size=".16 .28" pos="0 .28 0" quat=".7071 .7071 0 0"/>
<body name="yaw" pos="0 {BASE[1]} 0"><joint name="yaw" axis="0 1 0"/><geom type="sphere" size=".13"/>
<body name="upper"><joint name="shoulder" axis="0 0 1"/><geom type="capsule" fromto="0 0 0 {L[0]} 0 0" size=".075"/>
<body name="fore" pos="{L[0]} 0 0"><joint name="elbow" axis="0 0 1"/><geom type="capsule" fromto="0 0 0 {L[1]} 0 0" size=".06"/>
<body name="hand" pos="{L[1]} 0 0"><joint name="wrist" axis="0 0 1"/><geom type="capsule" fromto="0 0 0 {L[2] - BALL - .03} 0 0" size=".045"/><site name="grip" pos="{L[2]} 0 0"/></body></body></body></body></body>
<body name="ball" pos="0 5 0"><freejoint/><geom size="{BALL}" mass=".6"/></body></worldbody>
<equality><weld name="hold" site1="grip" site2="b" solref="0.001 1"/></equality></mujoco>""".replace(f'<geom size="{BALL}" mass=".6"/>', f'<geom size="{BALL}" mass=".6"/><site name="b"/>')


def reach(p, hand):
    """Joint angles that put the grip at p with the hand at a given slope, elbow up."""
    w = np.asarray(p[:2]) - L[2] * np.array([math.cos(hand), math.sin(hand)]) - BASE[:2]
    c = (w @ w - L[0] ** 2 - L[1] ** 2) / (2 * L[0] * L[1])
    e = math.acos(np.clip(c, -1, 1))
    s = math.atan2(w[1], w[0]) - math.atan2(L[1] * math.sin(e), L[0] + L[1] * math.cos(e))
    return np.array([0, s, e, hand - s - e])


def rates(q, v):
    a = np.cumsum(q[1:])
    d = np.array([[-l * math.sin(x), l * math.cos(x)] for l, x in zip(L, a)])
    J = np.stack([d[k:].sum(0) for k in range(3)], 1)
    return np.r_[0, np.linalg.pinv(J) @ v[:2]]


def quintic(q0, v0, q1, v1, T):
    """Smooth from one state to another, starting and ending without acceleration."""
    A = np.array([[T ** 3, T ** 4, T ** 5], [3 * T ** 2, 4 * T ** 3, 5 * T ** 4], [6 * T, 12 * T ** 2, 20 * T ** 3]])
    c = np.linalg.solve(A, np.stack([q1 - q0 - v0 * T, v1 - v0, 0 * q0]))
    return lambda t: (q0 + v0 * t + c[0] * t ** 3 + c[1] * t ** 4 + c[2] * t ** 5, v0 + 3 * c[0] * t ** 2 + 4 * c[1] * t ** 3 + 5 * c[2] * t ** 4, 6 * c[0] * t + 12 * c[1] * t ** 2 + 20 * c[2] * t ** 3)


def throw(error=(0, 0, 0), seconds=3.0, keep=5, wait=.5):
    """Returns times, poses of (yaw, upper, fore, hand, ball) as x y z qx qy qz qw, the release time and the ball's state then."""
    m = mj.MjModel.from_xml_string(XML)
    d, plan = mj.MjData(m), mj.MjData(m)
    v = velocity(np.array(error, float))[0]
    q1 = reach(FROM, math.radians(115))
    v1 = rates(q1, v)
    v1[0] = 0
    q0 = q1 - v1 * SWING * .3
    a, b = quintic(q0, 0 * v1, q1, v1, SWING), quintic(q1, v1, q1 + v1 * AFTER * .25, 0 * v1, AFTER)
    go = wait + SWING
    d.qpos[:4] = q0
    mj.mj_forward(m, d)
    s = d.site("grip").xpos
    d.qpos[4:7] = s
    d.qpos[7:11] = 0
    mj.mju_mat2Quat(d.qpos[7:11], d.site("grip").xmat)
    names = ["yaw", "upper", "fore", "hand", "ball"]
    out, ts, state, worst = [], [], None, 0.0
    for k in range(int(seconds / m.opt.timestep) + 1):
        t = k * m.opt.timestep
        if k % keep == 0:
            ts.append(t)
            out.append([[*d.body(n).xpos, *d.body(n).xquat[[1, 2, 3, 0]]] for n in names])
        q, w, acc = a(max(0.0, t - wait)) if t < go else b(min(t - go, AFTER))
        if t < wait:
            w, acc = 0 * w, 0 * acc
        if state is None and t >= go - 1e-9:
            d.eq_active[0] = 0
            state = d.qpos[4:7].copy(), d.qvel[4:7].copy()
        plan.qpos[:4], plan.qvel[:4], plan.qacc[:4] = q, w, acc            # torque the plan needs, ball in hand included, plus a correction
        plan.qpos[4:], plan.qvel[4:], plan.qacc[4:] = d.qpos[4:], 0, 0
        plan.eq_active[0] = 0
        mj.mj_inverse(m, plan)
        tau = plan.qfrc_inverse[:4].copy()
        if state is None:                        # the ball's own weight and inertia, carried by the hand
            J = np.zeros((3, m.nv))
            mj.mj_jacSite(m, plan, J, None, m.site("grip").id)
            Jd = np.zeros((3, m.nv))
            mj.mj_jacDot(m, plan, Jd, None, plan.site("grip").xpos, m.body("hand").id)
            tau += (J[:, :4].T @ (.6 * (J[:, :4] @ acc + Jd[:, :4] @ w + np.array([0, G, 0]))))
        d.qfrc_applied[:4] = tau + 4000 * (q - d.qpos[:4]) + 160 * (w - d.qvel[:4])
        worst = max(worst, float(abs(d.qfrc_applied[1:4]).max()))
        mj.mj_step(m, d)
    return np.array(ts), np.array(out), go, state, worst
