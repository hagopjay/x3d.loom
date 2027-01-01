"""Each engine takes a Scene read from an X3D file and gives back poses [frames, bodies, 7] at `every` steps, with their times.

Nothing sleeps and nobody adds damping. The engines do not share code here: MuJoCo solves a convex problem over soft contacts, Kamino
(Newton) solves hard contacts with a proximal method, Rapier and Bullet sweep over impulses. Agreement between them says something."""
from __future__ import annotations

import numpy as np

from .scene import Scene, axis_angle, rot

NAMES = ("mujoco", "mujoco-euler", "kamino", "rapier", "bullet")


def motor(b, t):
    return np.array([np.interp(t, b.path[0], np.asarray(b.path[1])[:, k]) for k in range(3)])


def _loop(sc: Scene, h, every, step, read):
    n = int(round(sc.seconds / h))
    out, t = [read()], [0.0]
    for k in range(n):
        step(k * h)
        if (k + 1) % every == 0:
            out.append(read())
            t.append((k + 1) * h)
    return np.array(t), np.array(out)


def _pose0(sc):
    return np.array([[*b.p, *b.q] for b in sc.bodies], float)


def mujoco(sc: Scene, h=None, every=1, integrator="implicitfast", hard=1.0, each=None):
    import mujoco as mj
    h = h or sc.step
    f = lambda v: " ".join(repr(float(x)) for x in np.ravel(v))
    wx = lambda q: (q[3], *q[:3])
    X = [f'<mujoco><compiler balanceinertia="false"/><option gravity="{f(sc.gravity)}" timestep="{h!r}" integrator="{integrator}" cone="elliptic" impratio="20" tolerance="1e-12" iterations="200"><flag multiccd="enable"/></option>',
         f'<default><geom condim="3" friction="{sc.friction!r} 0 0" solref="{2.01 * h * hard!r} 1" solimp="0.99 0.9999 0.0001 0.5 2"/></default><asset>']
    for i, b in enumerate(sc.bodies):
        X += [f'<mesh name="m{i}_{k}" vertex="{f(s.size)}"/>' for k, s in enumerate(b.shapes) if s.kind == "hull"]
    X.append("</asset><worldbody>")
    free, mocap = [], []
    for i, b in enumerate(sc.bodies):
        X.append(f'<body name="b{i}" pos="{f(b.p)}" quat="{f(wx(b.q))}"' + (' mocap="true">' if b.path is not None else ">"))
        if b.mass:
            X.append(f'<freejoint/><inertial pos="0 0 0" mass="{b.mass!r}" diaginertia="{f(b.inertia)}"/>')
            free.append(i)
        elif b.path is not None:
            mocap.append(i)
        for k, s in enumerate(b.shapes if b.collide else ()):
            q = s.q
            kind = "mesh" if s.kind == "hull" else s.kind
            size = {"box": lambda: [x / 2 for x in s.size], "sphere": lambda: s.size, "cylinder": lambda: [s.size[0], s.size[1] / 2], "hull": lambda: None}[s.kind]()
            if kind == "cylinder":                                       # MuJoCo's cylinder stands on z
                from .scene import qmul, turn
                q = qmul(q, turn((1, 0, 0), np.pi / 2))
            X.append(f'<geom type="{kind}" pos="{f(s.p)}" quat="{f(wx(q))}"' + (f' mesh="m{i}_{k}"' if kind == "mesh" else f' size="{f(size)}"') + "/>")
        X.append("</body>")
    X.append("</worldbody><equality>")
    index = {b.name: i for i, b in enumerate(sc.bodies)}
    for j in sc.joints:
        a, b = sc.bodies[index[j.a]], index[j.b]
        A, B = index[j.a], b
        if j.kind == "ball":
            local = rot(np.array([-a.q[0], -a.q[1], -a.q[2], a.q[3]]), np.subtract(j.at, a.p))
            X.append(f'<connect body1="b{A}" body2="b{B}" anchor="{f(local)}" solref="{2.01 * h!r} 1" solimp="0.99 0.9999 0.001"/>')
        else:
            raise NotImplementedError("hinge")
    X.append("</equality><contact>" + "".join(f'<exclude body1="b{index[j.a]}" body2="b{index[j.b]}"/>' for j in sc.joints) + "</contact></mujoco>")
    m = mj.MjModel.from_xml_string("".join(X))
    d = mj.MjData(m)
    # a hull's frame is moved by the compiler to its own centre and axes, which changes nothing here because the body's inertia is given
    for n, i in enumerate(free):
        b = sc.bodies[i]
        d.qvel[6 * n:6 * n + 3] = b.v
        d.qvel[6 * n + 3:6 * n + 6] = rot(np.array([-b.q[0], -b.q[1], -b.q[2], b.q[3]]), b.w)
    base = _pose0(sc)

    def read():
        P = base.copy()
        q = d.qpos.reshape(-1, 7)
        P[free, :3], P[free, 3:6], P[free, 6] = q[:, :3], q[:, 4:], q[:, 3]
        for k, i in enumerate(mocap):
            P[i, :3] = d.mocap_pos[k]
        return P

    def step(t):
        for k, i in enumerate(mocap):
            d.mocap_pos[k] = motor(sc.bodies[i], t + h)
        if each:                                 # a test rig may change the world as it goes
            each(m, t, d)
        mj.mj_step(m, d)
    return _loop(sc, h, every, step, read)


def rapier(sc: Scene, h=None, every=1, iterations=4):
    import rapier3d as R
    h = h or sc.step
    w = R.PhysicsWorld(gravity=tuple(sc.gravity))
    ip = w.integration_parameters
    ip.dt, ip.num_solver_iterations = h, iterations
    H, name = [], {}
    sa = lambda q: tuple(axis_angle(q)[:3] * axis_angle(q)[3])
    for b in sc.bodies:
        kind = R.RigidBodyType.DYNAMIC if b.mass else R.RigidBodyType.KINEMATIC_POSITION_BASED if b.path is not None else R.RigidBodyType.FIXED
        rb = R.RigidBodyBuilder(kind).translation(tuple(b.p)).rotation(sa(b.q)).linvel(tuple(b.v)).angvel(tuple(b.w)).can_sleep(False).gyroscopic_forces(True)
        cs = []
        for s in b.shapes:
            c = {"box": lambda: R.Collider.cuboid(*[x / 2 for x in s.size]), "sphere": lambda: R.Collider.ball(s.size[0]), "cylinder": lambda: R.Collider.cylinder(s.size[1] / 2, s.size[0]),
                 "hull": lambda: R.Collider.convex_hull(np.array(s.size, float))}[s.kind]()
            c = c.translation(tuple(s.p)).rotation(sa(s.q)).friction(sc.friction).restitution(0.0)
            if b.mass:
                c = c.density(0.0)
            if not b.collide:
                c = c.collision_groups(R.InteractionGroups(R.Group.NONE, R.Group.NONE))
            cs.append(c)
        if b.mass:
            rb = rb.additional_mass_properties(R.MassProperties((0, 0, 0), b.mass, tuple(b.inertia)))
        H.append(w.add_body(rb, cs))
        name[b.name] = len(H) - 1
    for j in sc.joints:
        A, B = sc.bodies[name[j.a]], sc.bodies[name[j.b]]
        loc = lambda b: tuple(rot(np.array([-b.q[0], -b.q[1], -b.q[2], b.q[3]]), np.subtract(j.at, b.p)))
        w.impulse_joints.insert(H[name[j.a]], H[name[j.b]], R.SphericalJointBuilder().local_anchor1(loc(A)).local_anchor2(loc(B)).contacts_enabled(False).build(), True)

    def read():
        P = []
        for k in H:
            b = w.rigid_bodies[k]
            p, q = b.translation, b.rotation
            P.append([p.x, p.y, p.z, q.i, q.j, q.k, q.w])
        return P

    def step(t):
        for k, b in zip(H, sc.bodies):
            if b.path is not None:
                w.rigid_bodies[k].set_next_kinematic_translation(tuple(motor(b, t + h)))
        w.step()
    return _loop(sc, h, every, step, read)


def bullet(sc: Scene, h=None, every=1, iterations=200, gyro=True):
    import pybullet as p
    h = h or sc.step
    c = p.connect(p.DIRECT)
    kw = dict(physicsClientId=c)
    p.setGravity(*sc.gravity, **kw)
    p.setPhysicsEngineParameter(fixedTimeStep=h, numSolverIterations=iterations, numSubSteps=0, contactERP=.2, **kw)
    H, name = [], {}
    for b in sc.bodies:
        ids = []
        for s in b.shapes if b.collide else ():
            g = {"box": lambda: dict(shapeType=p.GEOM_BOX, halfExtents=[x / 2 for x in s.size]), "sphere": lambda: dict(shapeType=p.GEOM_SPHERE, radius=s.size[0]),
                 "cylinder": lambda: dict(shapeType=p.GEOM_CYLINDER, radius=s.size[0], height=s.size[1]), "hull": lambda: dict(shapeType=p.GEOM_MESH, vertices=[list(v) for v in s.size])}[s.kind]()
            q = s.q
            if s.kind == "cylinder":
                from .scene import qmul, turn
                q = qmul(q, turn((1, 0, 0), np.pi / 2))
            ids.append((g, list(map(float, s.p)), list(map(float, q))))
        if len(ids) == 1:
            col = p.createCollisionShape(**ids[0][0], collisionFramePosition=ids[0][1], collisionFrameOrientation=ids[0][2], **kw)
        else:
            col = -1
        if len(ids) > 1:                                               # one Bullet body for each static piece, or an array for a moving one
            if b.mass:
                arr = {k: [g.get(k, d) for g, _, _ in ids] for k, d in (("shapeType", None), ("halfExtents", [0, 0, 0]), ("radius", 0))}
                col = p.createCollisionShapeArray(shapeTypes=arr["shapeType"], halfExtents=arr["halfExtents"], radii=arr["radius"], lengths=[g.get("height", 0) for g, _, _ in ids],
                                                  collisionFramePositions=[a for _, a, _ in ids], collisionFrameOrientations=[a for _, _, a in ids], **kw)
            else:
                for g, sp, sq in ids:
                    k = p.createMultiBody(0, p.createCollisionShape(**g, **kw), -1, list(np.add(b.p, rot(b.q, sp))), list(p.multiplyTransforms([0, 0, 0], b.q, [0, 0, 0], sq)[1]), **kw)
                    p.changeDynamics(k, -1, lateralFriction=sc.friction ** .5, restitution=0, **kw)
        i = p.createMultiBody(b.mass, col, -1, list(map(float, b.p)), list(map(float, b.q)), **kw)
        extra = dict(localInertiaDiagonal=list(b.inertia), linearDamping=0, angularDamping=0, activationState=p.ACTIVATION_STATE_DISABLE_SLEEPING, maxJointVelocity=1e4) if b.mass else {}
        p.changeDynamics(i, -1, lateralFriction=sc.friction ** .5, restitution=0, collisionMargin=.0002, **extra, **kw)            # Bullet multiplies the pair
        if b.mass:
            p.resetBaseVelocity(i, list(b.v), list(b.w), **kw)
        H.append(i)
        name[b.name] = i
    by = {b.name: b for b in sc.bodies}
    for j in sc.joints:
        loc = lambda b: list(rot(np.array([-b.q[0], -b.q[1], -b.q[2], b.q[3]]), np.subtract(j.at, b.p)))
        k = p.createConstraint(name[j.a], -1, name[j.b], -1, p.JOINT_POINT2POINT, [0, 0, 0], loc(by[j.a]), loc(by[j.b]), **kw)
        p.changeConstraint(k, maxForce=1e9, **kw)
        p.setCollisionFilterPair(name[j.a], name[j.b], -1, -1, 0, **kw)

    def read():
        return [sum(map(list, p.getBasePositionAndOrientation(i, **kw)), []) for i in H]

    def step(t):
        for i, b in zip(H, sc.bodies):
            if b.path is not None:
                p.resetBasePositionAndOrientation(i, list(motor(b, t + h)), list(b.q), **kw)
        p.stepSimulation(**kw)
    out = _loop(sc, h, every, step, read)
    p.disconnect(c)
    return out


def kamino(sc: Scene, h=None, every=1, contacts_max=400, **conf_):
    """Newton 1.9's Kamino: hard contacts and joints together, solved by a proximal ADMM. On the processor here, in single precision."""
    import newton
    import warp as wp
    wp.config.quiet = True
    h = h or sc.step
    mb = newton.ModelBuilder(up_axis=newton.Axis.Y, gravity=tuple(map(float, sc.gravity)))
    newton.solvers.SolverKamino.register_custom_attributes(mb)
    H, name = [], {}
    X = lambda p, q: wp.transform(wp.vec3(*map(float, p)), wp.quat(*map(float, q)))
    for b in sc.bodies:
        cfg = newton.ModelBuilder.ShapeConfig(density=0.0, mu=sc.friction, restitution=0.0, margin=0.0, gap=.01, has_shape_collision=b.collide)
        moving = bool(b.mass) or b.path is not None
        i = mb.add_body(xform=X(b.p, b.q), mass=b.mass or 1.0, inertia=wp.mat33(*np.diag(b.inertia if b.mass else (1, 1, 1)).ravel()), lock_inertia=True, is_kinematic=not b.mass, label=b.name) if moving else -1
        for s in b.shapes:
            x = X(s.p, s.q) if moving else X(np.add(b.p, rot(b.q, s.p)), wp.mul(wp.quat(*map(float, b.q)), wp.quat(*map(float, s.q))))
            if s.kind == "box":
                mb.add_shape_box(i, xform=x, hx=s.size[0] / 2, hy=s.size[1] / 2, hz=s.size[2] / 2, cfg=cfg)
            elif s.kind == "sphere":
                mb.add_shape_sphere(i, xform=x, radius=s.size[0], cfg=cfg)
            elif s.kind == "cylinder":
                x = x * wp.transform(wp.vec3(), wp.quat_from_axis_angle(wp.vec3(1, 0, 0), float(np.pi / 2)))
                mb.add_shape_cylinder(i, xform=x, radius=s.size[0], half_height=s.size[1] / 2, cfg=cfg)
            else:
                tri = [(f[0], f[k], f[k + 1]) for f in s.faces for k in range(1, len(f) - 1)]
                mb.add_shape_convex_hull(i, xform=x, mesh=newton.Mesh(np.array(s.size, np.float32), np.array(tri, np.int32).ravel()), cfg=cfg)
        H.append(i)
        name[b.name] = i
    if sc.joints:
        raise NotImplementedError("joints")
    model = mb.finalize(device="cpu")
    pipe = newton.CollisionPipeline(model, rigid_contact_max=contacts_max)
    conf = newton.solvers.SolverKamino.Config.from_model(model)
    for k, v in conf_.items():
        setattr(conf, k, v)
    solver = newton.solvers.SolverKamino(model, conf)
    a, b_ = model.state(), model.state()
    qd = a.body_qd.numpy()
    for i, b in zip(H, sc.bodies):
        if b.mass:
            qd[i] = [*b.v, *b.w]
    a.body_qd.assign(qd)
    contacts, control = pipe.contacts(), model.control()
    base, live = _pose0(sc), [(k, i) for k, i in enumerate(H) if i >= 0]
    S = [a, b_]

    def read():
        P = base.copy()
        q = S[0].body_q.numpy()
        for k, i in live:
            P[k] = q[i]
        return P

    def step(t):
        S[0].clear_forces()
        pipe.collide(S[0], contacts)
        solver.step(S[0], S[1], control, contacts, h)
        S.reverse()
    return _loop(sc, h, every, step, read)


def run(engine, sc, **kw):
    if engine == "mujoco-euler":
        return mujoco(sc, integrator="Euler", **kw)
    if engine == "mujoco-rk4":
        return mujoco(sc, integrator="RK4", **kw)
    return {"mujoco": mujoco, "rapier": rapier, "bullet": bullet, "kamino": kamino}[engine](sc, **kw)
