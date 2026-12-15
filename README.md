# PhaseLoRA for SmolVLA

**Authors:** Ishan Meher, Param Desai, Jet Lin

**Project website:** [shanmehr.github.io/phaselora-smolvla](https://shanmehr.github.io/phaselora-smolvla/)

This repository implements and evaluates PhaseLoRA for the SmolVLA vision-language-action policy on the LIBERO dataset and simulation tasks. The main implementation is in [`phaselora/train_phase_lora.py`](phaselora/train_phase_lora.py); evaluation is in [`phaselora/phase_lora_simul.py`](phaselora/phase_lora_simul.py).

## What PhaseLoRA is

LoRA adapts a frozen model using a low-rank update to selected linear layers. PhaseLoRA conditions that update on the control regime, so the effective adapter can vary with task progress and whether the robot is in an interaction-intensive phase.

Each adapted layer has one shared low-rank matrix `A` and four `B` matrices. The router produces two values in `[0, 1]`, `P` and `E`, which condition the update:

```text
ΔW(P, E) = (B_base + P·B_p + E·B_e + P·E·B_pe) A
```

The pretrained SmolVLA weights are frozen. The adapter matrices and router are trained. Adapter injection targets the action expert's attention projections (`q_proj`, `k_proj`, `v_proj`, `o_proj`) and MLP projections (`gate_proj`, `up_proj`, `down_proj`).

The paper describes `P` as fine-control tendency and `E` as event/boundary intensity. In this repository's weak-supervision implementation, the target for `P` is normalized frame position within an episode; the target for `E` is based on a nearby gripper transition or low arm-action magnitude. These are heuristic proxies, rather than manually annotated phase labels, and the `P` proxy differs from the paper's described motion-derived target.

The router combines pooled vision-language prefix embeddings, robot state, and a history of recent actions. A GRU processes temporal action features, including actions, changes, jerk, and gripper activity, and two sigmoid heads predict `P` and `E`. At inference, it maintains recent executed-action history and resets that history between episodes. Routing values are broadcast to the adapted layers without changing the transformer forward implementation.

## Implementation steps

The repository's PhaseLoRA workflow follows these steps:

1. **Load the pretrained policy and dataset.** Training uses `HuggingFaceVLA/smolvla_libero` with `lerobot/libero`, and uses the dataset's normalization statistics in the policy processors.
2. **Inject routed adapters.** The target action-expert linear layers are wrapped with the four-component PhaseLoRA update. Base model weights are frozen; adapter weights are initialized with zero `B` matrices. Adapter weights use float32 to avoid optimizer underflow with lower-precision base weights.
3. **Attach the router.** The router consumes pooled prefix embeddings, proprioceptive state, and temporally encoded recent actions. The action-history length and action-chunk prefix are controlled by `PhaseLoRAConfig`.
4. **Create weak router targets from demonstrations.** `P` is the frame index divided by the episode's final frame index. `E` is positive around a gripper transition or when the local mean arm-action magnitude falls below the fine-motion threshold. These are heuristic labels derived from the action data, not manually annotated phase labels.
5. **Train jointly.** The policy action loss is combined with weighted router supervision losses. The script supports validation, action metrics, periodic checkpoints, and resuming training from a checkpoint.
6. **Evaluate closed loop.** The simulation script restores the base model, PhaseLoRA adapters, router, and saved processors, then runs LIBERO episodes and records outcomes. The default evaluation task is `libero_spatial`.

This is a single-bank PhaseLoRA implementation: the four `B` components share one `A` matrix. The code comments identify multi-bank adapters as a possible future extension.

## PhaseLoRA-SP: combining phase routing with adaptive capacity

[`phaselora_sp/train_phase_lora_sp.py`](phaselora_sp/train_phase_lora_sp.py) is a hybrid experiment that combines the PhaseLoRA adaptation used for SmolVLA's action expert with LoRA-SP's adaptive multi-expert adapters on selected non-action-expert layers.

LoRA-SP (the repository's LoRA-MSP implementation) provides multiple low-rank experts and a learned router that allocates their capacity to inputs. The PhaseLoRA-SP variant keeps PhaseLoRA's `P` and `E` router, action-history features, and weakly supervised phase targets for the action expert. It adds LoRA-MSP adapters to other selected projections, including state and action projection/time-MLP layers, while excluding the action expert and PhaseLoRA router from LoRA-MSP wrapping. The current LoRA-MSP configuration uses rank 16, 16 experts, a target threshold of 0.9, and spectral loss.

Training combines the SmolVLA action loss with PhaseLoRA router supervision and LoRA-MSP spectral, balance, and router `z` losses. This gives the experiment two complementary adaptation mechanisms: phase-conditioned updates where action generation occurs, and input-dependent expert capacity in the additional wrapped layers. Relative to plain PhaseLoRA, the intended improvement is extra adaptive capacity outside the action expert; relative to plain LoRA-SP, it adds explicit phase/interaction conditioning and weakly supervised temporal routing for action generation. These are design goals of the hybrid; the README makes no claim of measured gains without comparative evaluation results.

The hybrid training entry point is:

```bash
pixi run -e cuda python -m phaselora_sp.train_phase_lora_sp
```

Its defaults differ from the main PhaseLoRA script (rank 16, learning rate `1e-4`, batch size 3, and up to 12,000 steps). Review the constants in `phaselora_sp/train_phase_lora_sp.py` before starting a run. The LoRA-SP adapter wrapper is loaded from the sibling `LoRA-SP` checkout at the repository root, so that checkout must be present for this hybrid implementation to import.

## Setup

Install [Pixi](https://pixi.prefix.dev/latest/installation/) and install dependencies from the repository root. The project is primarily configured for Linux with an NVIDIA GPU; the macOS environment is provided for development and may require `--frozen`.

```bash
# Linux/NVIDIA
pixi install -e cuda

# macOS Apple Silicon
pixi install -e macos --frozen
```

The default environment can also be installed with `pixi install`. `environment.yml` and `nvidia-environment.yml` are exported Conda environment files; Pixi is the intended environment manager.

## Train PhaseLoRA

From the repository root, run:

```bash
pixi run -e cuda train_phase_lora
```

On macOS, use:

```bash
pixi run -e macos --frozen train_phase_lora
```

The training entry point and default settings are in `phaselora/train_phase_lora.py`. Current defaults include rank 16, learning rate `1e-4`, batch size 10, gradient accumulation over 4 steps, and a 6,000-step training run. Checkpoints are written under `outputs/smolvla_phase_lora_16_libero/`, including periodic, best, and final checkpoints. Adjust the constants and `PhaseLoRAConfig` in that file for a different run.

The training script handles `SIGTERM`, `SIGINT`, and `SIGUSR1` by requesting a checkpoint after the current step, which is useful for scheduled HPC jobs.

## Evaluate a checkpoint

Pass a saved checkpoint directory to the simulation entry point:

```bash
pixi run -e cuda phase_lora_simul -- \
  --checkpoint outputs/smolvla_phase_lora_16_libero/checkpoint_best \
  --task libero_spatial \
  --episodes 10
```

The evaluator also accepts a `step_*` checkpoint directory or the `phase_lora.pt` file. Useful options include `--task-ids all` (or comma-separated IDs 0–9), `--start-seed`, `--device auto|cuda|mps|cpu`, and `--output-dir`. `--n-action-steps` optionally overrides the replanning horizon saved in the checkpoint. Run `--help` for the complete argument list.

## Checkpoints and results

PhaseLoRA checkpoints store the adapter and router weights, PhaseLoRA configuration, base model ID, policy configuration, preprocessing and postprocessing pipelines, and (when saved for resuming) training state. Keep the complete checkpoint directory together when moving it for evaluation.

Collected result statistics are available in [Box](https://ucdavis.box.com/s/tm6fb5hv475oy5ixrsveo0g3s1mh2unx). For transferring files to or from UC Davis Hive with `rclone`, see the [HPC data transfer guide](https://docs.hpc.ucdavis.edu/data-transfer/).

### LIBERO Spatial evaluation snapshot

The checked-in evaluation summary reports 63 successes in 100 episodes (63.0%); its 95% Wilson interval is 53.2–71.8%. Each of the ten tasks was evaluated for ten episodes, so per-task estimates have wide uncertainty. These results describe this run and are not a controlled comparison against paper baselines.

![PhaseLoRA router and control-conditioned low-rank update](docs/assets/phase-lora-method.svg)

![LIBERO Spatial PhaseLoRA success rates by task, with 95% confidence intervals](docs/assets/task-success.svg)

The generated chart data comes from [`video_outputs/eval_info_lora16_spatial.json`](video_outputs/eval_info_lora16_spatial.json). Regenerate the chart and the website's metrics data after updating the evaluation JSON with:

```bash
python scripts/build_site_assets.py
```

### Videos and GitHub Pages

The gallery is in [the project site](https://shanmehr.github.io/phaselora-smolvla/). A GitHub Actions workflow publishes `docs/` to GitHub Pages on pushes to `main` and on manual runs; set the repository's Pages build source to **GitHub Actions** in Settings if it is not already configured. The site offers a task and episode selector, plus success/failure filtering.

The evaluation includes 20 rollout clips: two episodes from each of the ten LIBERO Spatial tasks. The source videos are in `video_outputs/videos/`; `python scripts/build_site_assets.py` copies them into the Pages artifact and regenerates the task chart, metric data, and video manifest from the evaluation JSON.

Example successful rollout, Task 0 / Episode 0 (seed 42):

<video src="docs/videos/libero_spatial_0/eval_episode_0.mp4" controls preload="metadata" width="720"></video>

Example unsuccessful rollout, Task 2 / Episode 0 (seed 42):

<video src="docs/videos/libero_spatial_2/eval_episode_0.mp4" controls preload="metadata" width="720"></video>

## Reference

This implementation is adapted from [PhaseLoRA](https://github.com/Grinffin/PhaseLoRA), *Control-Regime-Conditioned Low-Rank Adaptation for Continuous-Action Vision-Language-Action Policies*. LoRA-SP background: [Adaptive Capacity Allocation for Vision Language Action Fine-tuning](https://arxiv.org/abs/2603.07404).
