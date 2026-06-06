Category 1: Perception Failure
Definition: The robot's sensory processing pipeline produces incorrect or insufficient information about the world, causing downstream failure. The fault lies in the perception subsystem — sensors, feature extractors, object detectors, depth estimators, or their integration.
Includes:

Sensor noise causing incorrect state estimates (depth sensor returning garbage values on transparent surfaces)
Object detection model failing to recognize out-of-training-distribution objects
Occlusion causing incomplete scene understanding that the system does not handle
Incorrect depth estimation due to lighting conditions
Sensor fusion errors where modalities conflict and no resolution strategy exists

Excludes:

Perception failure caused by hardware fault (broken sensor, loose connection) → Hardware Failure
Perception failure caused by the model encountering a distribution it was never trained on → Distribution Shift (when the cause is training distribution mismatch, not a pipeline design error)

The overlap with Distribution Shift: This is the first hard boundary. The same event — an object detector failing on a transparent object — could be classified as Perception Failure (the model architecture does not handle transparency) or Distribution Shift (transparent objects were not in the training data). The distinction turns on what the source text identifies as the root cause. If the author says "our model lacks the capability to handle specular surfaces," that is Perception Failure. If the author says "our training set contained no transparent objects," that is Distribution Shift. If both are stated, classify under both.
Precedent literature: Delecki et al. (2022) characterize LiDAR perception failures under adverse weather conditions, distinguishing between weather-induced noise (Perception Failure) and policy-level failure to respond to degraded input (closer to Planning or Control Failure).

Category 2: Planning Failure
Definition: The robot's planning system fails to produce a valid, executable plan given correct world state information. The fault lies in the planner — motion planner, task planner, or task-and-motion planner — not in how the world state was perceived.
Includes:

Sampling-based planner failing to find a feasible path within computational limits (RRT timeout)
Deadlock in joint-space planning
Task planner producing a logically valid but physically infeasible action sequence
TAMP failure to resolve between high-level task goals and low-level motion constraints
Planner assuming geometric properties (object rigidity, clearance) that do not hold

Excludes:

Planner failing because it received incorrect world state → Perception Failure (the fault is upstream)
Planner failing because the task goal was underspecified → Task Specification Failure
Controller failing to track a trajectory the planner successfully produced → Control Failure

Key distinction — planning vs. control: Orthey et al. (2024) make this distinction explicit. A planning failure is about the existence of a plan: the planner either found no valid trajectory or found one that was incorrect. A control failure is about the execution of a plan: a valid trajectory existed, but the controller failed to track it. Confusing these two is common in papers that use "trajectory failure" loosely.

Category 3: Control Failure
Definition: The robot's control system fails to execute a plan or maintain stable behavior, even when a valid plan exists and the world state is correctly perceived. The fault lies in the controller — gains, architecture, stability margins, or handling of disturbances.
Includes:

Oscillation or limit cycling due to incorrect control gains
Divergence of a learned controller under perturbations not seen during training
Control instability at the boundary of the robot's physical workspace
Failure to recover from unexpected contact or disturbance
Integral windup causing saturation

Excludes:

Physical hardware preventing execution of a valid control signal → Hardware Failure
Controller failing because the plan it was executing was already infeasible → Planning Failure

Note: Many papers label this "instability" without identifying root cause. Where the source says only that oscillation occurred without diagnosing why, this should be flagged as an incomplete classification rather than assigned confidently.

Category 4: Sim-to-Real Gap
Definition: The fault arises specifically from discrepancies between a simulated training environment and physical deployment. The system performed correctly in simulation but fails on real hardware due to unmodeled or incorrectly modeled physical properties.
Includes:

Contact dynamics modeled too simply in simulation (no deformable surfaces)
Actuator dynamics not modeled (motor latency, backlash)
Sensor noise not modeled or underestimated in simulation
Visual appearance differences between rendered and real images (texture, lighting)
Domain randomization insufficient to cover the real deployment distribution

Excludes:

A policy trained on real data from distribution A failing on real deployment from distribution B → Distribution Shift (no simulation is involved)

The critical boundary with Distribution Shift: Sim-to-real gap is a special case of distribution shift where the training distribution is simulated and the deployment distribution is real. This is not just a taxonomic technicality — the root causes are different, and so are the fixes. Sim-to-real failures are addressed by better simulation modeling, domain randomization, or domain adaptation. Distribution shift failures may have nothing to do with simulation and require different interventions (data augmentation on real data, online adaptation, covariate shift correction).
The test: if both training and deployment are real-world environments, it is Distribution Shift regardless of how large the performance gap is. If training was in simulation and deployment is real, it is Sim-to-Real Gap. Cases where both contribute (simulated training followed by real-world fine-tuning that still doesn't generalize) should be classified under both.
Precedent literature: Salvato et al. (2021) catalog the specific physical properties most likely to cause sim-to-real failures, organized by failure cause: contact dynamics, actuation model, sensor model, and visual appearance. This decomposition is useful for subcategory design if the taxonomy is later refined.

Category 5: Distribution Shift
Definition: The fault arises from a mismatch between the distribution of conditions encountered during training and the distribution encountered at deployment, where both training and deployment may be real-world environments. The system was not trained to handle the conditions it faces.
Includes:

A policy trained under daytime lighting failing under nighttime or artificial lighting
A manipulation policy trained on smooth surfaces failing on textured surfaces
A navigation policy trained in one building layout failing in a structurally different one
Covariate shift: input distribution changes while the label/reward structure stays the same
Concept shift: the relationship between inputs and correct behavior changes

Excludes:

The training distribution being simulated rather than real → Sim-to-Real Gap
Failure because the training data was insufficient in quantity → Data Quality Issue
Failure because the reward function did not encode the correct objective → Reward Misspecification

The overlap with Generalization Failure: The original ten-category plan included a "Generalization Failure" category. This is removed in this draft. Generalization failure is a description of a property of the failure (it did not generalize) rather than a cause. Every entry in Distribution Shift, Sim-to-Real Gap, and Reward Misspecification is a generalization failure. Retaining it as a peer category produces constant boundary confusion: almost anything could be labeled Generalization Failure, which makes it useless for retrieval. If post-stress-test evidence shows there is a class of failures that genuinely do not fit any other category and are specifically about generalization, the category can be reintroduced with a narrow definition.

Category 6: Reward Misspecification
Definition: The fault lies in the reward function design. The policy learned to maximize a reward signal that does not accurately capture the intended task objective, producing behavior that scores well on the reward but fails on the actual task.
Includes:

Specification gaming: the agent finds an unintended shortcut that achieves high reward (e.g., a simulated robot discovering it can achieve forward motion by falling rather than walking)
Reward hacking: the agent exploits measurement artifacts in the reward (e.g., achieving contact with an object rather than stable grasping, because contact triggers the reward)
Incomplete reward: a reward that correctly captures part of the objective but ignores critical constraints (fast locomotion without penalizing joint stress)
Proxy reward divergence: a proxy reward that correlated with the true objective during training but diverges under deployment conditions

Excludes:

The task goal itself being underspecified by the experimenter → Task Specification Failure
The policy failing to learn a good behavior despite a correct reward → Data Quality Issue, Distribution Shift, or other

Distinction from Task Specification Failure: Reward misspecification is a subtype of task specification failure in a philosophical sense, but operationally the two categories describe different things in papers. Task Specification Failure covers cases where the researcher failed to define the task goal correctly at all — the wrong task was specified. Reward Misspecification covers cases where the task goal was correctly understood but the reward function that operationalizes it was flawed. The distinction matters for retrieval because the remedies differ: wrong task goal → clarify the problem statement; wrong reward → redesign the reward function.
Precedent literature: Pan et al. (2022) is the primary reference for this category, providing a taxonomy of reward misspecification that includes misaligned objectives, reward hacking, and specification gaming with concrete examples.

Category 7: Data Quality Issue
Definition: The fault lies in the training data itself — not in how the model uses it, but in what the data contains. The training data is insufficient in quantity, incorrectly labeled, unrepresentative of the target task, or otherwise corrupted.
Includes:

Insufficient quantity of training data for the task complexity
Mislabeled demonstrations in imitation learning datasets
Training data covering a narrow distribution that does not reflect deployment diversity
Demonstrations collected from human operators with inconsistent strategies
Data collection artifacts (e.g., all demonstrations collected on one specific robot, creating robot-specific biases)

Excludes:

The model failing to generalize despite adequate data → Distribution Shift
The task being learned from a poorly specified reward → Reward Misspecification

Note: This category is expected to appear frequently in GitHub Issues (where users report bugs related to dataset preparation) and less frequently as a primary failure mode in papers, where authors tend to frame data limitations as a future work item rather than a root cause. This asymmetry should be visible in the source-type breakdown of the accuracy audit.

Category 8: Hardware Failure
Definition: The fault lies in the physical robot hardware — actuators, sensors as physical components, communication infrastructure, or power systems — rather than in software, algorithms, or learned models.
Includes:

Actuator failure or degradation (motor burnout, joint stiction, backlash)
Communication latency or dropout between components (ROS node communication failure)
Sensor hardware failure (broken depth camera, loose encoder connection)
Power system instability causing computation interruption
Driver-level errors below the software abstraction layer

Excludes:

Sensor producing correct hardware output but incorrect semantic interpretation → Perception Failure
Actuator receiving incorrect commands from a controller → Control Failure

Scope note: Hardware failures appear frequently in GitHub Issues from ROS2 and MoveIt2 but are underrepresented in academic papers, where broken hardware is typically treated as a nuisance to be discarded rather than a documented failure case. Papers that report hardware failure as a finding (e.g., reliability studies) are more likely to contribute to this category.

Category 9: Task Specification Failure
Definition: The fault lies in how the task itself was defined, prior to any algorithmic choices. The task goal, constraints, or success criteria were stated incorrectly, ambiguously, or incompletely by the experimenter or system designer.
Includes:

Ambiguous task goal leading to a policy that satisfies the letter but not the spirit of the task
Task constraints that are stated in natural language but not formalized correctly
Missing constraints that seem obvious but were not explicitly encoded (e.g., "move the cup" without specifying "without spilling")
Goal specification that is correct for one robot embodiment but incorrect for another

Excludes:

A correctly specified task whose reward operationalization was flawed → Reward Misspecification
A correctly specified task that the planner could not solve → Planning Failure

Why keep this separate from Reward Misspecification: Task specification failures occur upstream of any RL machinery. They can occur in non-RL settings (a motion planning objective that was written incorrectly, an imitation learning dataset labeled against the wrong success criterion). Reward Misspecification is specifically about the reward signal in RL.
Expected frequency: This category will be rare in the extracted database. Papers rarely publish failures that are attributable to the researcher defining the wrong task — such failures are usually silently corrected. GitHub Issues may surface this more, where users report that a system does not do what they expected because the task was underspecified in the API or documentation.