# `src/sim`

Layer 4. `kinetic` physics, `fluid` water, animation, audio, navigation, particles, vehicles, missions, time of day and weather.

103 files in 24 sub-areas. Generated from the file headers by `tools/gen_module_docs.py`: edit the header, not this page.

Read more: [problems: simulation](../handbook/problems/simulation.md).

## `src/sim/animation`

The state machine over clips, and inverse kinematics.

| File | What it does |
|---|---|
| `animator.axle` | a state machine over clips with crossfades between states. |
| `ik.axle` | inverse kinematics: reach a target by turning bones. |

## `src/sim/animation/clip`

Keyframe tracks, clips, their events and root motion.

| File | What it does |
|---|---|
| `animation_clip.axle` | an animation clip: tracks per bone, a length, a looping flag and event markers. |
| `clip_events.axle` | which event markers of a clip a stretch of playback crosses. |
| `event_buffer.axle` | the growing list of events a stretch of playback fired. |
| `quat_track.axle` | keyframe tracks of rotations sampled by time. |
| `root_motion.axle` | the movement a clip's root bone makes, as a delta to hand to the character. |
| `track_math.axle` | the interpolation modes and the time arithmetic that vector tracks and rotation tracks share. |
| `vec3_track.axle` | keyframe tracks of vectors (translation, scale) sampled by time. |

## `src/sim/animation/rig`

Skeletons, poses, blending, masks and skinning.

| File | What it does |
|---|---|
| `bone_mask.axle` | a weight factor for every bone, to blend part of a skeleton. |
| `pose.axle` | one local transform per bone, and the matrices derived from it. |
| `pose_blend.axle` | combining poses: crossfades, additive layers and per-bone masks. |
| `skeleton.axle` | the bone hierarchy of a rig: what never changes while it plays. |
| `skinning.axle` | linear blend skinning on the CPU. |

## `src/sim/audio`

A deterministic software mixer: voices, spatialisation, music tracks, offline rendering and a synthesiser.

| File | What it does |
|---|---|
| `audio_engine.axle` | the software mixer: voices, buses, listener and a soft-limited stereo output, with no device attached. |
| `audio_math.axle` | the few scalar functions audio needs, computed the same way on every machine. |
| `audio_offline.axle` | bouncing the engine's output to a WAV file. |
| `audio_spatial.axle` | where a sound is relative to the listener, and what that does to it. |
| `audio_voice.axle` | one sound being played: a position in a clip and everything that shapes it. |
| `music_track.axle` | a long clip that loops, described as data. |
| `synth.axle` | oscillators, an ADSR envelope and one-pole filters: the parts a sound is built from in code. |
| `synth_clips.axle` | ready-made clips built from the synth parts, so a game needs no audio files. |

## `src/sim/environment`

The time of day and the weather.

Read more: [problems: core, world, runtime](../handbook/problems/core-world-runtime.md).

| File | What it does |
|---|---|
| `sky_clock.axle` | the time of day, as a sun that moves and the numbers a sky needs. |
| `weather.axle` | a small weather machine: spells of one kind of weather, melting into the next. |

## `src/sim/fluid`

What the two water engines share: randomness keyed for parallel kernels.

Read more: [the fluid specification](../spec/fluid.md).

| File | What it does |
|---|---|
| `fluid_noise.axle` | deterministic randomness and small maths for code that runs on several threads. |

## `src/sim/fluid/column`

`FluidWorld`, the column-water engine a game drives.

Read more: [the fluid specification](../spec/fluid.md).

| File | What it does |
|---|---|
| `fluid_world.axle` | FluidWorld, the column-water simulation a game drives. |

## `src/sim/fluid/column/exchange`

What passes between columns and particles: breaking, foam, landing, impacts and vents.

Read more: [the fluid specification](../spec/fluid.md).

| File | What it does |
|---|---|
| `fluid_coupling.axle` | where particles give their water back to the columns: landing, splash and breakup. |
| `fluid_emit.axle` | where the columns give water to the air: breaking crests and surfaces thrown up. |
| `fluid_foam.axle` | whitewater coverage and turbulence, two fields over the columns that a renderer reads. |
| `fluid_impact.axle` | an object hitting the water: displacement, an outward shock, and spray. |
| `fluid_particles.axle` | the particle layer of a world: its populations, its solvers, and the order they run in. |
| `fluid_surface.axle` | what the surface of the columns is doing: its velocity, its steepness, and where it breaks. |
| `fluid_vent.axle` | a vent: a conduit that throws a powerful column of water out of the pool, after a dome of water has been pushed up under it. |

## `src/sim/fluid/column/field`

The columns: state, rules, transfer law, sources and sampling.

Read more: [the fluid specification](../spec/fluid.md).

| File | What it does |
|---|---|
| `fluid_emitters.axle` | where water enters and leaves the world outside the pipes: sources, drains and spills. |
| `fluid_field.axle` | the state of a column world: ground, water, external load, and the head they make. |
| `fluid_ground.axle` | the one question the fluid simulation asks of the terrain: how high is the ground here? |
| `fluid_pipes.axle` | the transfer law: how water crosses the frontier between two columns. |
| `fluid_rules.axle` | the vocabulary a game uses to configure and observe a `FluidWorld`. |
| `fluid_sample.axle` | reading the column fields between column centres. |
| `fluid_tick.axle` | the bookkeeping one tick of the pipe model runs on: who is awake, what was touched, how the frontiers are numbered. |

## `src/sim/fluid/column/particle`

The particle layer: storage, parameters, flight and the liquid solver.

Read more: [the fluid specification](../spec/fluid.md).

| File | What it does |
|---|---|
| `fluid_aloft.axle` | spray in ballistic flight. |
| `fluid_grid.axle` | the spatial hash that finds a particle's neighbours, built by counting sort. |
| `fluid_liquid.axle` | the liquid particles as a true fluid: position-based fluids on a spatial hash. |
| `fluid_particle.axle` | the particle vocabulary of a `FluidWorld`: what a game or a renderer reads of the water that left the heightfield. |
| `fluid_particle_params.axle` | every number that shapes the particle layer, one struct per module. |
| `fluid_pool.axle` | the storage of one population of particles, and the population the layer is made of. |
| `fluid_runner.axle` | the stages of the particle solver as parallel loops, bit-identical for any thread count. |
| `fluid_spawn.axle` | making particles, with the radius each population wants. |

## `src/sim/fluid/shallow`

`HydroWorld`, the metric shallow-water engine, and its parallel runner.

Read more: [the fluid specification](../spec/fluid.md).

| File | What it does |
|---|---|
| `hydro_runner.axle` | the passes of a substep as parallel loops, bit-identical for any thread count. |
| `hydro_world.axle` | HydroWorld, the metric water simulation a game or a scene drives: rivers, lakes and waterfalls. |

## `src/sim/fluid/shallow/airborne`

Water off the grid: overfalls, jets, flight, landing and drifters.

Read more: [the fluid specification](../spec/fluid.md).

| File | What it does |
|---|---|
| `hydro_air.axle` | what becomes of airborne water: landing, splash, breakup and foam, in one serial phase. |
| `hydro_drifters.axle` | markers that ride the water for real: they float, they fall, they float on. |
| `hydro_lips.axle` | overfalls: where the bed drops away and the water leaves it in a falling curtain. |
| `hydro_particles.axle` | the airborne water of the metric engine: storage and the ballistic flight kernel. |
| `hydro_vents.axle` | jets: a conduit that throws water into the air, a geyser, a fountain, a firehose. |

## `src/sim/fluid/shallow/grid`

The grid: parameters, flux, passes, sources and sampling.

Read more: [the fluid specification](../spec/fluid.md).

| File | What it does |
|---|---|
| `hydro_grid.axle` | the state of the metric water engine: one padded, row-major structure-of-arrays grid. |
| `hydro_params.axle` | every number that shapes the shallow-water engine and its overfall particles. |
| `hydro_passes.axle` | the tile loops of one substep: faces, positivity, update, and the surface fields. |
| `hydro_sample.axle` | reading the grid between cell centres, for a renderer, a boat or a sound. |
| `hydro_scheme.axle` | the constants of one substep of the shallow-water solver, and why the scheme is the one it is. |
| `hydro_sources.axle` | inflows and sinks: the declared places where the world gains and loses water. |

## `src/sim/kinetic`

`PhysicsWorld`, its queries and debug drawing.

| File | What it does |
|---|---|
| `debug_draw.axle` | the world as plain lines and points, for any renderer to draw. |
| `physics_query.axle` | questions about the world that do not change it: ray casts and overlap tests. |
| `physics_world.axle` | PhysicsWorld, the rigid-body simulation a game talks to. |

## `src/sim/kinetic/body`

Rigid bodies: storage, solver copy, measures and the state hash.

| File | What it does |
|---|---|
| `body_store.axle` | every rigid body of a physics world, one array per property. |
| `physics_measure.axle` | conserved quantities of a physics world: energy and momentum. |
| `solver_state.axle` | the flat working copy of body motion that the constraint solvers iterate on. |
| `state_hash.axle` | a fingerprint of a whole physics state, for determinism checks and replays. |

## `src/sim/kinetic/contact`

Broad and narrow phase, contact buffers and sets.

| File | What it does |
|---|---|
| `broad_phase.axle` | finds the pairs of bodies whose bounding boxes overlap. |
| `contact_buffer.axle` | the scratch space a narrow-phase test writes its contact points into. |
| `contact_set.axle` | the contacts of one step, as the solver and the debug view see them. |
| `kinetic_sort.axle` | the stable sorts kinetic uses to keep every iteration order deterministic. |
| `narrow.axle` | picks the contact test for a pair of shapes. |
| `narrow_basic.axle` | contact generation for spheres, capsules and planes. |
| `narrow_box.axle` | contact generation for oriented boxes: against spheres, capsules and each other. |

## `src/sim/kinetic/shape`

Collision shapes and the geometry they share.

| File | What it does |
|---|---|
| `clip_poly.axle` | a small convex polygon that can be cut by planes, for clipping box faces against each other. |
| `kinetic_geometry.axle` | closest-point queries on segments and boxes that the narrow phase and the ray casts share. |
| `shape.axle` | the collision shapes of kinetic and what they weigh. |

## `src/sim/kinetic/solve`

Contact and joint solvers, sleeping and the settings they read.

| File | What it does |
|---|---|
| `contact_solver.axle` | sequential impulses for contacts: non-penetration, Coulomb friction and restitution. |
| `joint_set.axle` | the joints of a world: what they connect and the solver's working values for each. |
| `joint_solver.axle` | sequential impulses for ball-and-socket, distance and hinge joints. |
| `physics_settings.axle` | the tunable numbers of a physics world, gathered in one value. |
| `sleeper.axle` | puts resting groups of bodies to sleep and wakes them when something touches them. |

## `src/sim/mission`

Missions: text form, book, checks, play state and saves.

Read more: [problems: core, world, runtime](../handbook/problems/core-world-runtime.md).

| File | What it does |
|---|---|
| `mission_board.axle` | the play state of missions: a state machine per mission fed by a queue of events. |
| `mission_book.axle` | the definitions of missions: what they ask, in which order, and what they pay. |
| `mission_check.axle` | the list of problems a mission book's validation found. |
| `mission_raw.axle` | the plain numbers of play state that the save format reads and writes. |
| `mission_save.axle` | the play state of missions as bytes, and back. |
| `mission_text.axle` | missions written as text, read into a `MissionBook`. |

## `src/sim/navigation`

How agents move along a path.

| File | What it does |
|---|---|
| `steering.axle` | how an agent moves along a path without bumping into its neighbours. |

## `src/sim/navigation/grid`

Path finding on grids: A*, smoothing, sight lines and flow fields.

| File | What it does |
|---|---|
| `flow_field.axle` | a Dijkstra map towards one or more goals, for many agents at once. |
| `grid_line.axle` | whether a straight line over a grid map crosses only walkable cells. |
| `grid_map.axle` | a walkability and cost grid for path finding. |
| `grid_path.axle` | a route over grid cells, and line-of-sight smoothing of it. |
| `grid_pathfinder.axle` | A* on a `GridMap`. |

## `src/sim/navigation/mesh`

Navigation meshes, their paths and the funnel.

| File | What it does |
|---|---|
| `funnel.axle` | the funnel algorithm that straightens a corridor of portals into the shortest path. |
| `nav_path.axle` | the path a navigation mesh query returns. |
| `navmesh.axle` | a navigation mesh of convex polygons joined by portals, with A* over the portals. |
| `navmesh_grid.axle` | a navigation mesh made from a walkability grid. |

## `src/sim/particles`

The particle effect model: spawns, ticks and the clock that drives them.

Read more: [view layers](../handbook/render/15-view-layers.md).

| File | What it does |
|---|---|
| `particles.axle` | sparks, motes, embers and leaves: a pool of plain arrays moved by a stack of closed ops. |

## `src/sim/vehicle`

An arcade car as a pure function of its state.

Read more: [problems: core, world, runtime](../handbook/problems/core-world-runtime.md).

| File | What it does |
|---|---|
| `vehicle_model.axle` | an arcade car as a pure function: (parameters, state, input, ground) -> next state. |
| `vehicle_params.axle` | what a car is made of, as numbers. |
| `vehicle_state.axle` | a car at one instant, and what the driver asks of it. |
