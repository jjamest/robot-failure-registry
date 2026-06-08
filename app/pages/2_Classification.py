import streamlit as st

from app.ui import FAVICON_PATH, inject_sidebar_logo

st.set_page_config(page_title="Classification - Robot Failure Registry", layout="wide", page_icon=str(FAVICON_PATH))

inject_sidebar_logo()

st.title("How Failures Are Classified")

st.markdown("""
The Robot Failure Registry (RFR) categorizes failures by their underlying root cause rather than surface-level symptoms. This approach follows the fault-error-failure hierarchy established in dependable systems research, in which a fault is the adjudged cause of an error, distinct from the observable failure it produces (Avizienis et al., 2004). For example, while a failed manipulation attempt may present visually as a "grasping error," the root cause may originate in upstream perception, kinematic planning, or downstream control loops.
The RFR utilizes a taxonomy of nine mutually exclusive categories, derived from a review of failure classification frameworks across robotics and safety-critical systems literature. When category boundaries overlap, classification relies on the explicit diagnosis provided within the source text.
""")

st.divider()

st.header("1. Perception Failure")
st.markdown("""
The sensory processing pipeline generates incorrect or insufficient environmental state estimates, causing downstream subsystem failure. The fault is isolated to the perception subsystem (e.g., sensors, feature extractors, object detectors, or state estimators).
            
##### Inclusions:
- Sensor noise resulting in corrupted state estimates (e.g., specular or transparent surfaces causing artifacting in depth data).
- Object detection model inference failures on novel geometries.
- Unmapped or unhandled occlusions causing incomplete scene graphs.
- Sensor fusion conflicts lacking an algorithmic resolution strategy.
##### Exclusions:
- Physical component degradation or electrical failure (Hardware Failure).
- Model inference degradation caused purely by an out-of-distribution environment (Distribution Shift).
            
If an object detector fails on a reflective surface, classification is determined by the author's diagnosis. If the text cites an architectural inability to process specular data, it is a Perception Failure. If the text cites a lack of reflective surfaces in the training set, it is a Distribution Shift. If both are present, apply both tags.
""")

st.header("2. Planning Failure")
st.markdown("""
The planning subsystem fails to generate a valid, executable trajectory or action sequence despite receiving an accurate world state. This applies to motion planners, task planners, and Task-and-Motion Planning (TAMP) frameworks.
##### Inclusions:
- Sampling-based planner timeouts (e.g., RRT computational limits exceeded).
- Kinematic or joint-space deadlocks.
- Task planners generating logically valid but physically unrealizable action sequences.
- Planners operating on invalid geometric assumptions (e.g., assuming rigid-body physics for deformable objects).
##### Exclusions:
- Upstream data errors causing the planner to calculate trajectories based on an incorrect world state (Perception Failure).
- Ambiguous or under-defined target goals (Task Specification Failure).
- Failure to execute a mathematically valid trajectory (Control Failure).
            
Planning failures dictate that a valid trajectory could not be computed, or the computed trajectory was mathematically incorrect. Control failures dictate that a valid trajectory existed, but the physical hardware could not track it accurately.
""")

st.header("3. Control Failure")
st.markdown("""
The control subsystem fails to track a valid trajectory or maintain system stability given accurate state estimation and a feasible plan.

##### Inclusions:
- Limit cycling or tracking oscillations caused by unoptimized control gains ($K_p, K_i, K_d$).
- Policy divergence under physical perturbations not experienced during training.
- Kinematic instability at workspace boundaries or singularities.
- Actuator saturation due to integral windup.
##### Exclusions:
- Physical inability of the actuator to deliver commanded torque (Hardware Failure).
- Tracking errors resulting from an inherently infeasible or discontinuous input trajectory (Planning Failure).
""")

st.header("4. Sim-to-Real Gap")
st.markdown("""
System performance degrades during physical deployment due to unmodeled or incorrectly modeled physical properties within the simulated training environment.

##### Inclusions:
- Inaccurate contact dynamics modeling (e.g., idealized rigid contacts replacing soft-body deformation).
- Unmodeled actuator dynamics (e.g., motor latency, backlash, or thermal throttling).
- Underestimated or idealized sensor noise profiles.Visual domain discrepancies between rendered imagery and physical camera streams.
##### Exclusions:
- Performance degradation between two distinct real-world environments (Distribution Shift).

Sim-to-Real Gap applies exclusively when training occurs in simulation and deployment occurs on physical hardware. If both environments are real-world, it maps to Distribution Shift. For pipelines utilizing simulation training followed by real-world fine-tuning, apply both categories if generalization fails.
""")

st.header("5. Distribution Shift")
st.markdown("""
Performance degrades due to a statistical mismatch between the real-world training distribution and the real-world deployment distribution.
            
##### Inclusions:
- Environmental lighting changes (e.g., day-to-night transitions or artificial glare).
- Surface texture variations altering friction coefficients or visual features.
- Covariate shift (input distribution changes while optimal policy mapping remains constant).
- Concept shift (the underlying relationship between inputs and target behaviors changes).
##### Exclusions:
- Discrepancies originating from simulated training data (Sim-to-Real Gap).
- Insufficient data volume preventing model convergence (Data Quality Issue).
- Policy optimization tracking flawed optimization targets (Reward Misspecification).
""")

st.header("6. Reward Misspecification")
st.markdown("""
The mathematical reward function optimized during Reinforcement Learning (RL) fails to align with the true task objective. The agent successfully maximizes the reward signal via unintended behaviors.
            
##### Inclusions:
- Specification gaming (e.g., a locomotion agent maximizing velocity by falling forward or exploiting physics engine flaws).
- Reward hacking (e.g., an agent triggering touch sensors to collect grasping rewards without securing the object).
- Incomplete reward formulations that omit critical system constraints (e.g., optimizing velocity while neglecting joint stress limits).
- Proxy reward divergence during out-of-distribution deployment.
##### Exclusions:
- Flawed task definition prior to algorithm implementation (Task Specification Failure).
""")

st.header("7. Data Quality Issue")
st.markdown("""
The underlying training dataset is mathematically or structurally insufficient, unrepresentative, or corrupted, independent of model architecture choices.

##### Inclusions:
- Insufficient sample size relative to the task's degrees of freedom.
- Mislabeled or corrupted demonstration sequences in imitation learning datasets.
- Dataset narrowness restricting distribution coverage.Conflicting or non-convergent human demonstration strategies.
- Hardware-specific biases embedded during collection (e.g., data collected entirely on a single kinematic chain).
##### Exclusions:
- Failure to generalize from a mathematically sound and representative dataset (Distribution Shift).
- Algorithmic optimization issues resulting from faulty target generation (Reward Misspecification).
""")

st.header("8. Hardware Failure")
st.markdown("""
Structural, mechanical, or low-level electrical faults within the physical robot architecture prevent execution of valid software commands.

##### Inclusions:
- Mechanical actuator failure (e.g., motor burnout, gear stiction, or severe backlash).
- Inter-component communication drops or bus latency (e.g., ROS node serialization delays or packet loss).
- Sensor hardware failure (e.g., fried camera boards or loose encoder pins).Power rail drops causing compute throttling or resets.
##### Exclusions:
- Sensors functioning nominally but generating unhandled data profiles (Perception Failure).
- Nominal actuators executing bad control loop outputs (Control Failure).
""")

st.header("9. Task Specification Failure")
st.markdown("""
The task criteria, environmental constraints, or success metrics are formulated incorrectly, ambiguously, or incompletely prior to any algorithmic or implementation choices.

##### Inclusions:
- Ambiguous goal states allowing a system to meet the literal success criteria while failing the functional task.
- Natural language constraints omitted from formal system bounds.
- Implicit operational assumptions left un-codified (e.g., commanding a liquid transfer task without specifying spill constraints).
- Goal structures tied to specific kinematic configurations that fail when evaluated on alternative embodiments.
##### Exclusions:
- Flawed reward signal engineering on a well-defined task objective (Reward Misspecification).
- Failure to solve a logically and completely specified path matrix (Planning Failure).
""")
