<a href="https://nonlocally.org"><img src="https://raw.githubusercontent.com/nonlocally/.github/main/profile/logo-research.svg" alt="nonlocally research" width="276"></a>

**nonlocally** works toward automated research, out of the [Quantum Photonics & AI Group](https://qp.mit.edu/) at MIT. We build AI systems that carry out real pieces of science and engineering, and use them on open problems in physics and computation.

Models can now lay out a photonic circuit, run its simulation, and draft a formal proof. For that to move science forward, researchers need to own the intelligence their work depends on, and every result needs a check that does not rest on the model that produced it: a proof Lean accepts, a test that passes, a simulation that reproduces, or a measurement.

## What we work on

- **Physics in Lean.** Formalizing physics in Lean 4 and contributing upstream to [Physlib](https://github.com/leanprover-community/physlib), from classical mechanics (the simple pendulum) to optics.
- **Learning with light.** Studying whether fixed photonic circuits can learn tasks in context from examples in their input, and what that costs in photons and loss.
- **Verifiable science and research contracts.** Evaluating agents on end-to-end science and engineering tasks against pre-registered rubrics, and running [research.nonlocally.org](https://research.nonlocally.org), where Lean theorems carry escrowed rewards checked by an automated judge.
- **Open models and agent infrastructure.** Running open-weight models on our own GPUs and building the open training ([`operator`](https://github.com/nonlocally/operator)) and fleet communication ([`com8`](https://github.com/nonlocally/com8)) stack researchers use to own their workflows.

## Repositories

| Repository | Summary |
|---|---|
| [`operator`](https://github.com/nonlocally/operator) | Single-node LoRA SFT and online Dr. GRPO (`nlop`) for dense and large MoE models (0.8B–595B on 1–8 GPUs), with MoE router replay and custom verifiable reward servers. |
| [`com8`](https://github.com/nonlocally/com8) | Stateful agent fleet communication protocol: persistent agent identities, messaging, and execution across sessions and machines for Claude Code, Codex, and Antigravity. |
| [`agent-plugins`](https://github.com/nonlocally/agent-plugins) | MCP servers and skills connecting Claude Code, Codex, and Antigravity to nonlocally's research market and platform tools. |
| [`model-switcher`](https://github.com/nonlocally/model-switcher) | Multi-account launcher and tmux session rotator (`ms`) for Claude Code and Codex. |
| [`physlib`](https://github.com/nonlocally/physlib) | Public contribution fork of [Physlib](https://github.com/leanprover-community/physlib) for formalizing physics in Lean 4. |
| [`homebrew-tap`](https://github.com/nonlocally/homebrew-tap) | Homebrew formulae for nonlocally tools (`brew install nonlocally/tap/com8`). |

---

[nonlocally.org](https://nonlocally.org) · [Research contracts](https://research.nonlocally.org) · [Docs](https://docs.nonlocally.org) · [Blog](https://blog.nonlocally.org) · [MIT Quantum Photonics & AI Group](https://qp.mit.edu/) · [ssh@nonlocally.com](mailto:ssh@nonlocally.com)
