# Presentation & Slide Calibration Examples (EN / ZH)

Each pair contrasts a common failure mode with an audience-projected, medium-appropriate rewrite.

## Track A — External Analysis & Narrative Reports (Markdown / Doc)

### 1. Leaked repo plumbing & vague hype → positive anchor + concrete mechanism (ZH)

- **Bad**: `本仓库通过 .config/devcraft.toml 和 check-docs.sh（BD001–BD070）实现了最强大的治理能力，它不是普通工具，而是最佳实践。`
- **Good**: `devcraft 位于“团队作业规程”与“自动化质检体系”的交集：文档、代码与运行环境规则写入统一项目契约，确定性校验程序在提交前拦住链接断裂、篇幅超限与密钥外泄。`

### 2. Flat gray wall of prose → Markdown hierarchy tree + inline facets (ZH)

- **Bad**: `项目治理包括文档治理代码治理环境治理，其中代码治理又有约束前移和核心前沿隔离和反作弊棘轮，另外还有便携协作包括人机沟通跨模型协作科研检索。`
- **Good**:
  - **项目治理**（归属具体项目）
    - **代码治理**：通过**约束前移**、**核心与前沿双区隔离**与**反作弊棘轮**，覆盖格式、静态纠错、架构边界与设计健康度四个检查层。
  - **便携协作**（归属个人工作站）
    - **跨模型协作**：采用异构单轮盲审与盲审合议，降低自查退化与群体盲从风险。

### 3. Ungrounded superlative & standalone binary contrast (EN)

- **Bad**: `This is the best framework for every team. It is not just a linter—it is a complete operating system.`
- **Good**: `The kit delivers high leverage for multi-collaborator, AI-intensive engineering and research teams by pairing declarative contracts with deterministic static gates; disposable scripts gain little from full governance.`

## Track B — Slides & Presentation Decks

### 4. Serialization scaffolding leaking into slide title/subtitle (ZH)

- **Bad**:
  - Title: `核心能力：- 文档治理 - 代码治理 - 环境治理`
  - Subtitle: `结论：1. 软硬分层 2. 跨平台中立`
- **Good**:
  - Title: `确定性门禁与 AI 工作流分层，守住跨机器研发一致性`
  - Visual body: 2-column diagram contrasting *Project Governance (Docs / Code / Env)* and *Portable Collaboration (Human / Multi-Model / Research)*.
  - Speaker notes: `Explains how repo contracts stay separate from personal workstation preferences.`

### 5. Topic-label slide title → assertion title + separated speaker notes (EN)

- **Bad**:
  - Title: `Multi-Agent Review Architecture`
  - Body: Six dense bullets explaining Degeneration-of-Thought, Groupthink, worktree flags, and retry counts.
- **Good**:
  - Title: `Single-round blind cross-model review prevents self-audit drift and groupthink`
  - Visual body: 3-box flow (`Primary Architect` → `Cold Heterogeneous Reviewer (Read-Only)` → `Evidence Verification: Adopt / Reframe / Reject`).
  - Speaker notes: `Cite empirical failure modes (Degeneration-of-Thought in self-review, sycophantic convergence in multi-round debate) and mention the 2-iteration circuit breaker if asked.`
