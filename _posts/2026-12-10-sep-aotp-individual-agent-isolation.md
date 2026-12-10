---
layout: sep-aotp-technical
title: "Building a Distributed Agentic Offensive Security Platform: SEP, AOTP and a Ten-Node Strix Halo RDMA Fabric"
date: 2026-12-10
author: unattributed
categories: [ai-security, security-architecture, security-engineering, offensive-security, infrastructure, self-hosting]
tags: [sep, aotp, agentic-security, ai-agents, agentic-orchestration, docker, microvm, kvm, libvirt, isolation, evidence-driven-engineering, local-inference, strix-halo, amd, rocm, vllm, langchain, langgraph, deep-agents, contextual-engine, distributed-inference, 25gbe, rdma, roce-v2, osmap, openbsd, responsible-disclosure]
description: "The self-hosted SEP and AOTP reference architecture for authorized agentic security assessments: engagement and agent isolation, ten AMD Strix Halo nodes on a 25GbE RDMA fabric, durable evidence, regional infrastructure and protected communications through OSMAP and openbsd-mailstack."
excerpt: "A virtual machine per engagement isolates clients. A virtual machine per agent isolates autonomous execution. A dedicated distributed inference fabric makes larger models accessible, while evidence and agentic correspondence remain bound to accountable engagement authority."
robots: index,follow
draft: false
---

## Abstract

The most consequential design decision in an agentic security platform is not which language model it runs. It is where that model's decisions become actions, which resources those actions can reach, and what survives when the execution environment is compromised, interrupted or discarded.

Docker's adoption of microVMs for local agent sandboxes offers a useful industry reference. Rather than removing containers from the developer workflow, Docker places agent-controlled container operations behind a virtual machine boundary. Each local sandbox has a guest kernel and a private Docker Engine. The agent can operate inside a genuine development environment without receiving the authority of the host Docker daemon.

This architecture brings together two projects I have been developing: the Security Engagement Platform (SEP) and the Agentic Offensive Testing Platform (AOTP). SEP uses engagement-specific KVM virtual machines with Docker workloads inside them. AOTP implements agentic orchestration using LangChain, LangGraph, LangChain Deep Agents and a Campaign Context Engine selected according to the assigned engagement type. Its deterministic Python application layer separates model-assisted reasoning from authority, execution and evidence verification.

The next architectural evolution is individual agent isolation within a broader engagement-isolated infrastructure. It extends the existing Docker and KVM design rather than replacing it.

The compute roadmap specifies one 128 GB AMD Strix Halo system for development, two for model-partitioning qualification, four for the reference implementation and ten for the target cluster, connected through a dedicated 25GbE RDMA-capable Ethernet fabric. The architecture retains the existing Debian execution infrastructure. Thailand hosts the non-destructive research laboratory; the regional deployment roadmap assigns independent physical client-serving clusters to Ottawa, Virginia and Bern, with physically dedicated infrastructure as a separate client deployment option. The modular AMD cluster is the selected research architecture over an additional ASUS ExpertCenter Pro ET900N G3 with NVIDIA GB300 on economic and architectural grounds: aggregate capacity, incremental procurement and flexible model placement. This selection does not establish performance parity.

Two companion projects complete the reference architecture: OSMAP (OpenBSD Secure Mail Access Platform) and openbsd-mailstack. Together they define a separate communications domain for authorized in-house security teams and researchers working within explicit bug bounty program rules. They supply neither execution authority nor inference-fabric services.

**Implementation status and reading convention.** This article defines the selected architecture in the present tense: component responsibilities and mandatory boundaries are design decisions, not predictions. Existing SEP engagement isolation, engagement-scoped agentic correspondence and the reported HTTP2ZAP recovery are operational capabilities reported by the project owner; AMD's four-node results are vendor evidence. The existing AOTP LangChain, LangGraph and Deep Agents implementation and contextual-engine design are distinct from the SEP integration milestone. The vLLM-only migration, individual agent VMs, the ten-node RDMA configuration and regional and dedicated-client deployments remain engineering and deployment milestones. Present-tense descriptions of those designs specify required behavior, not claims of completed implementation, independent validation or commercial readiness.

## 1. The problem is execution authority, not intelligence

In my earlier [Controlled Agentic Offensive Security series overview](https://github.com/unattributed/unattributed.github.io/blob/main/_posts/2026-06-29-controlled-agentic-offensive-security-series-overview.md), I argued that static prompts cannot run campaigns. A campaign needs durable state, context, scoped authority, execution, evidence, review and recovery.

The infrastructure question follows from that argument. What happens when a model's output becomes a shell command, a source-code change, a container build or an authorized security test?

Unlike a conventional service with a comparatively fixed set of operations, an agent can generate a new program, install a dependency, run unfamiliar tooling and react to unexpected input. A target application, document, repository, tool response or model-generated artifact can contain instructions. None of these inputs constitutes execution authority. Even a legitimate task can result in accidental destructive action.

A prompt can describe the limits of a task. It cannot enforce a filesystem boundary, prevent a network connection or revoke a credential after a process starts. Those controls must exist outside the model and outside any execution context that the model can modify.

The distinction matters particularly for security engineering, where investigation benefits from methodological freedom. The infrastructure grants agents room to work creatively within assigned scope and enforces restrictions through the exposed interfaces. Human approval governs changes in authority, not every routine analytical decision within an already authorized task. This separation preserves investigative autonomy without allowing a model to authorize itself.

## 2. Why a conventional container is not always the right outer boundary

<figure>
  <a href="{{ '/assets/images/sep-aotp-agent-isolation/01-container-boundary.svg' | relative_url }}" title="View full-size diagram">
    <img src="{{ '/assets/images/sep-aotp-agent-isolation/01-container-boundary.svg' | relative_url }}" alt="Three containers share a Docker Engine and Linux host kernel; the kernel is a shared trust dependency." loading="lazy" />
  </a>
  <figcaption>Figure 1. A conventional Linux Docker host. The containers have separate execution contexts but depend on the same kernel.</figcaption>
</figure>

Linux containers use facilities such as namespaces and control groups to separate processes and manage resources. Capabilities, seccomp, user namespaces and mandatory access control can further constrain their authority. Docker describes both these protections and the security implications of daemon access in its [Engine security documentation][docker-engine-security].

The important difference is that conventional Linux containers do not provide an independent guest kernel. A kernel vulnerability, an overly permissive runtime configuration or a privileged host integration can undermine the intended boundary.

The Docker control socket is an especially relevant example. An agent that needs to construct images and launch workloads may be given access to a rootful Docker daemon. That daemon can perform highly privileged operations on its own host. A socket mount is therefore not simply access to another developer tool; it is delegation of substantial infrastructure authority. Rootless execution can reduce the impact, but it does not create a separate kernel.

This does not make containers unsuitable for agents in general. A fixed-function, unprivileged analysis worker with no daemon access, minimal mounts and constrained egress can be a sensible container workload. An autonomous agent that must manipulate its own software stack presents a different risk profile.

## 3. Docker Sandboxes: retain containers, change the trust boundary

In its April 16, 2026 [engineering article][docker-microvms], Docker explains why it chose microVMs for autonomous coding workflows. Its design addresses the friction of general-purpose virtual machines while preserving the development capabilities agents need. Docker's published [local isolation model][docker-isolation] and [architecture documentation][docker-architecture] describe the corresponding kernel, daemon, workspace and network boundaries.

<figure>
  <a href="{{ '/assets/images/sep-aotp-agent-isolation/02-docker-microvm-boundary.svg' | relative_url }}" title="View full-size diagram">
    <img src="{{ '/assets/images/sep-aotp-agent-isolation/02-docker-microvm-boundary.svg' | relative_url }}" alt="Two microVMs each contain an agent, its own Docker Engine and guest kernel, with separate virtual machine boundaries." loading="lazy" />
  </a>
  <figcaption>Figure 2. Conceptual local Docker Sandboxes architecture, independently redrawn from Docker's published design. Explicit host integrations remain outside the guest trust boundary.</figcaption>
</figure>

The significant architectural change is not the disappearance of Docker containers. It is the relocation of container-management authority into an isolated guest. An agent can have substantial authority over its own guest and still lack access to the host's Docker Engine.

A microVM is a virtual machine optimized for a narrower execution and lifecycle model. It is not a fundamentally different class of security guarantee. Its guest kernel and virtual machine monitor (VMM) still require maintenance, and the hypervisor, virtual devices and host integrations remain part of the trusted computing base.

Docker's design also demonstrates why the VM boundary cannot be considered in isolation. Local sandbox workspaces may be explicitly shared with the host. Network and credential brokering introduce additional trust relationships. In particular, Docker documents that local stdio Model Context Protocol (MCP) servers can run on the host rather than inside the sandbox [as described in its MCP gateway documentation][docker-mcp].

An agent may be isolated at the CPU and memory level while still holding permission to alter a shared repository or invoke a powerful external service. A VM is an important security control, not an unconditional guarantee of containment.

I am treating Docker Sandboxes here as an architectural reference, not proposing immediate product adoption. Docker's local sandbox implementation and a Linux KVM/libvirt deployment are distinct systems. The relevant principles can be applied without assuming feature parity, identical threat models or support on a particular Debian release.

## 4. SEP today: the engagement is the isolation unit

SEP is the operational foundation for security engagement management, repeatable assessment workflows, evidence, reporting and communications. It provides a structured environment around professional assessment work rather than attempting to substitute autonomous reasoning for the practitioner.

The existing execution design uses a Debian host, KVM/QEMU virtual machines managed through libvirt, and Docker workloads within the individual engagement guests. Separate engagement storage, network access, testing services and evidence are central to the model. Web assessment traffic can be mediated through the engagement's OWASP ZAP environment, with the HTTP2ZAP integration providing a path between programmatic test workflows and proxy-based evidence collection.

<figure>
  <a href="{{ '/assets/images/sep-aotp-agent-isolation/03-current-sep-engagement-isolation.svg' | relative_url }}" title="View full-size diagram">
    <img src="{{ '/assets/images/sep-aotp-agent-isolation/03-current-sep-engagement-isolation.svg' | relative_url }}" alt="Two independent SEP engagement virtual machines contain Docker workloads, ZAP and HTTP2ZAP, and separate engagement data storage." loading="lazy" />
  </a>
  <figcaption>Figure 3. Current SEP architectural pattern, generalized for publication. Engagement A and Engagement B represent separate authorized workspaces, not actual customer environments.</figcaption>
</figure>

A significant benefit of this design is that the guest is a useful operational and security boundary. A change to one engagement's test tooling need not alter another engagement. A guest can be recovered or stopped independently, and the engagement's data can remain associated with its dedicated storage.

It is not yet the same as isolating each agent. Multiple autonomous processes running in the same engagement guest may inherit overlapping filesystem, process, service or network permissions. Two different browser identities may also be available to shared components if the platform does not separately enforce session ownership.

The engagement remains the right unit for contractual scope, data ownership, reporting, lifecycle management and target connectivity. It is simply too coarse to be the only execution boundary for a future collaborative agent system.

## 5. AOTP: the agentic workflow and contextual engine

AOTP, the Agentic Offensive Testing Platform, combines the Python domain application with LangChain (LC), LangGraph (LG), LangChain Deep Agents and a Campaign Context Engine. These are architectural components of AOTP, not proposed replacements for it. Black Bag Security (BBS) selects the domain-specific Campaign Context Engine from the assigned engagement type and authorized objectives. The existing WebAppSec domain engine uses the OWASP Web Security Testing Guide (WSTG), including relevant web-service and API objectives within that engagement. WSTG is not the platform-wide methodology or coverage denominator. Earlier development records identify a campaign-level LangGraph orchestrator, persistent SQLite checkpoints, a Deep Agents supervisor and registered specialists, typed proposals and deterministic policy and evidence checks. The integrated reference architecture preserves this separation and selects vLLM as the sole model-serving engine. The vLLM-only migration and complete SEP integration remain qualification milestones; prior component tests do not establish those results.

The central distinction is between probabilistic reasoning and deterministic authority. LangChain normalizes the interaction with the model, Deep Agents decomposes reasoning tasks, LangGraph maintains workflow state, and the selected contextual engine provides engagement-specific campaign knowledge. The AOTP application validates proposals against authoritative state. SEP maintains engagement authority and observed execution evidence. None of the reasoning libraries independently grants permission to act.

<figure>
  <a href="{{ '/assets/images/sep-aotp-agent-isolation/09-aotp-agentic-workflow.svg' | relative_url }}" title="View full-size diagram">
    <img src="{{ '/assets/images/sep-aotp-agent-isolation/09-aotp-agentic-workflow.svg' | relative_url }}" alt="AOTP workflow showing LangGraph durable campaign state, the Campaign Context Engine, Deep Agents supervisor and specialists, LangChain typed model integration with vLLM, deterministic policy and SEP execution evidence, and human review." loading="lazy" />
  </a>
  <figcaption>Figure 4. AOTP logical workflow with engagement-type-based contextual engine selection. The existing reasoning and state-management components are integrated with the selected vLLM-only inference and SEP execution architecture. Arrows denote information and validated decisions, not unrestricted agent privileges.</figcaption>
</figure>

### 5.1. The component contract

<div class="technical-table" role="region" aria-label="AOTP agentic component responsibilities" tabindex="0" markdown="1">

| Component | Responsibility | Authority boundary |
| --- | --- | --- |
| LangChain (LC) | Model invocation, message normalization, structured outputs and integration adapters | Model output is a proposal, not authorization |
| LangGraph (LG) | Campaign state, transition routing, checkpoints, interruption and resumption | Workflow position does not confer execution privileges |
| LangChain Deep Agents | Supervisor planning, decomposition, specialist delegation and context management | Specialists return bounded advisory results |
| Campaign Context Engine | Engagement-selected domain knowledge, scope-bound facts, observations, evidence and domain-specific coverage | Selection and retrieved content cannot expand scope |
| AOTP Python domain layer | Deterministic policy, schema and semantic validation, budgets, disposition and verification | Authorizes only operations permitted by the engagement record |
| SEP | Engagement lifecycle, isolated execution services, operation journals and evidence custody | Independently verifies execution authority |
| vLLM | Local model serving, batching and qualified distributed inference | Has no target or tool authority |

</div>

LangChain's [structured-output documentation][lc-structured] defines the mechanism for typed model responses. Its Deep Agents [overview][lc-deep] and [subagent documentation][lc-subagents] describe the supervisor and specialist pattern. LangGraph's [persistence][lg-persistence] and [interrupt documentation][lg-interrupts] define the state and pause/resume primitives. AOTP adds the domain contracts; the libraries themselves do not provide an offensive security methodology or proof of an assessment result.

### 5.2. Campaign Context Engine: engagement-selected methodology and knowledge with provenance

AOTP separates its common orchestration runtime from the methodology of the assigned engagement. For Black Bag Security, the engagement type determines the Campaign Context Engine. The architecture does not assume that every assessment is a web application security assessment. LangChain, LangGraph and Deep Agents provide reusable reasoning and workflow infrastructure; the selected contextual engine defines the domain vocabulary, applicable methodology, objective inventory, evidence semantics and coverage model.

#### Engagement classification and engine selection

The authoritative SEP engagement record identifies the assessment type, authorized objectives, asset classes, rules of engagement, client restrictions and applicable methodology revisions. The AOTP domain layer resolves that assignment against an approved registry of contextual engines. A model does not select its own authority or substitute a methodology based on its interpretation of target content. The selected engine, methodology version and engagement-policy revision become explicit parts of campaign state and checkpoint provenance.

The existing WebAppSec engine is the first implemented domain engine. It uses the OWASP Web Security Testing Guide (WSTG) as the web application security methodology. OWASP defines WSTG for web applications and web services, not as a universal information security assessment standard. The following table defines the domain-selection design and illustrative expansion profiles; it does not claim that all listed engines are implemented or offered as qualified services.

<div class="technical-table" role="region" aria-label="Engagement-specific Campaign Context Engine selection" tabindex="0" markdown="1">

| Assigned engagement type | Methodology and knowledge profile | Coverage and evidence focus |
| --- | --- | --- |
| WebAppSec, including in-scope web APIs | OWASP WSTG, version pinned to the engagement; API-specific guidance where applicable | Applicable web application objectives, interfaces and observed control behavior |
| Mobile application security | OWASP MASVS and MASTG | Mobile platform controls, application components and applicable verification objectives |
| Network and infrastructure assessment | NIST SP 800-115 as a technical assessment reference, with engagement-specific requirements | Authorized systems, network boundaries, configuration and control observations |
| Cloud security assessment | Provider-specific official security guidance and agreed control objectives | Account, workload, identity and configuration boundaries |
| Source code and secure SDLC assessment | Agreed language, framework and secure engineering requirements | Reviewed components, source provenance, control implementation and validation records |
| Composite engagement | Separately versioned domain profiles bound to distinct workstreams | Domain-specific coverage, evidence references and an explicitly aggregated summary |

</div>

An authorized bug bounty program is an authorization and disclosure arrangement, not a universal technical methodology. Its permitted asset classes and assessment objectives determine the relevant contextual engine. An internal security team or contracted engagement uses the same selection principle. Program rules and contractual restrictions remain authoritative irrespective of the selected domain.

#### Context binding, evidence and lifecycle

A long-running assessment requires a representation of the campaign beyond a prompt or conversation transcript. The common context model records engagement and policy revision, domain and engine identifiers, methodology revision, asset inventory, trust boundaries, authorized identity references, observations and evidence identifiers, hypotheses and dispositions, applicable objectives, coverage status, prerequisites and workflow state. The domain engine adds the relevant technical schema. For WebAppSec, that schema includes application and API topology, authentication and session references, and WSTG objectives. Other domains use their own asset and objective models.

A context package contains the objective, relevant verified facts, explicit uncertainties, applicable constraints and references to supporting material. Specialists receive a versioned projection appropriate to the assigned workstream and data classification, not every credential, transcript or artifact in the engagement. Methodological knowledge and client-specific records remain distinct. Summaries retain lineage to original evidence; contradictory observations remain distinguishable until reconciled. AOTP's deterministic domain layer controls context admission and updates.

LangGraph preserves the selected engine identity and revision with the campaign checkpoint. Deep Agents receives the context projection for the assigned domain through LangChain. The engine selection governs which domain records and assessment objectives are applicable; it does not grant execution permissions. SEP retains authority over engagement scope and observed execution evidence. A missing, ambiguous or unqualified engine selection prevents admission to the corresponding assessment workstream. A change of scope or methodology requires a versioned, authorized transition rather than a silent substitution during resumption.

#### Coverage is domain-specific

The selected engine defines the meaning of an applicable objective, the required supporting evidence and the allowed disposition. A blocked objective remains blocked; an inconclusive observation remains inconclusive. No model-generated explanation converts either into a successful test. WSTG coverage is reported only for WebAppSec workstreams. A cloud, infrastructure or mobile assessment does not inherit a WSTG denominator. Composite engagements retain separate denominators and evidence lineage for each domain; the consolidated report explains their relationship without presenting incompatible measurements as one percentage.

This separation allows BBS to reuse AOTP's agentic orchestration across different assessment disciplines without conflating their methodologies, authority or evidence standards. The existing WebAppSec implementation remains distinct from qualification of additional domain engines and the engagement-selection integration described here.

### 5.3. LangChain and Deep Agents: structured reasoning and collaboration

LangChain supplies the model integration boundary. AOTP binds a qualified model through the vLLM OpenAI-compatible API, supplies scoped messages, and receives a typed result through the selected model adapter. Structured responses represent hypotheses, analytical proposals, evidence references and review recommendations. Schema validation establishes shape and type, not truth or permission. Application-side validation checks consistency with the task, source records and authority before any result influences an executable transition.

The Deep Agents supervisor manages decomposition and specialist reasoning. Existing development records identify campaign-planning, evidence-analysis and report-drafting roles; the architecture separates those responsibilities from the application services that perform authorized operations. Specialists work on bounded context projections and return concise, attributable outputs to the supervisor. Their independent contexts reduce prompt bloat and accidental cross-task contamination, but context isolation in a framework is not equivalent to a VM or tenant security boundary. The selected SEP integration adds those physical and service boundaries where required.

A specialist recommendation does not modify the rules of engagement, confirm a finding, publish a report or extend its tool privileges. Middleware constrains the exposed reasoning interfaces; the external application and SEP broker enforce the actual authority. Default framework capabilities are not automatically admitted to a campaign. AOTP records the model identity, request and response provenance, schema version and validation outcome so that an analyst can distinguish a reasoning artifact from an observed result.

### 5.4. LangGraph: durable campaign lifecycle

The campaign graph supplies a persistent execution context rather than an unbounded conversation loop. The existing AOTP implementation uses graph state and SQLite checkpointing to preserve progress across interruptions. The reference graph binds the engagement type, selected engine and methodology revision, current objective, context revision, outstanding work, evidence references, budget and terminal state to the campaign. Its conditional routing represents explicit application decisions: proceed, request missing information, revisit analysis, pause for review or terminate.

The logical lifecycle comprises the following stages. These describe component interactions and evidence requirements, not an autonomous exploitation procedure.

<div class="technical-table" role="region" aria-label="AOTP campaign workflow" tabindex="0" markdown="1">

| Stage | Responsible layer | Durable output |
| --- | --- | --- |
| Admit engagement | SEP and AOTP domain layer | Versioned authorization, engagement type and objective |
| Select contextual engine | AOTP domain layer | Approved domain engine and pinned methodology revision |
| Bind context | Campaign Context Engine | Scoped facts, source references, constraints and unresolved questions |
| Plan and delegate | Deep Agents through LangChain | Typed advisory proposals and specialist assignments |
| Evaluate proposal | Deterministic AOTP validation | Accepted, rejected or review-required decision |
| Request authorized work | SEP execution interface | Correlated operation identity and execution state |
| Reconcile result | SEP evidence services | Verified artifact or explicit unknown outcome |
| Review observation | Context Engine and specialist analysis | Attributed interpretation, uncertainty and coverage disposition |
| Route next state | LangGraph and domain layer | Checkpoint, review interruption, revised objective or terminal state |
| Communicate and close | SEP agentic correspondence and accountable engagement owner | Signed engagement updates, disclosure and closeout records |

</div>

The workflow is iterative: hypothesis, observation, analysis and refinement are distinct state transitions. A checkpoint captures progress but does not provide exactly-once semantics for an external side effect. A resumed graph revalidates current authority and reconciles outstanding operation identities before dispatching additional work. SEP's journal and artifact verification provide the complementary evidence boundary described in Section 9. If outcome or authority is unknown, the domain layer records the uncertainty instead of inferring success. Operator review is an explicit graph interruption where a decision exceeds the current authorization or requires independent judgment.

### 5.5. vLLM is the inference plane, not the agent runtime

The forward architecture specifies one inference-serving engine: vLLM. LangChain, LangGraph and Deep Agents remain the application-side reasoning and orchestration stack. AOTP's model adapter uses a private authenticated [OpenAI-compatible vLLM endpoint][vllm-api]; compatibility describes the API contract, not the use of an external hosted model. Each regional or dedicated-client deployment uses its own approved model artifacts and serving endpoints. The Thailand Strix Halo configuration uses the ROCm stack; the US GB300 uses the appropriate NVIDIA stack. Neither changes the AOTP campaign semantics.

The inference qualification contract measures typed-response fidelity, supported model and tokenizer combinations, context length, memory consumption, queue latency, prompt processing, token generation and representative task quality. A model that fits in memory but fails structured output or produces unreliable evidence interpretations is not a qualified AOTP model. Multi-node vLLM placement is an engineering concern of the inference plane; it does not require the application to distribute its graph state or authority across accelerator workers. Model workers receive only authorized inference context, never target connectivity or execution credentials.

<figure>
  <a href="{{ '/assets/images/sep-aotp-agent-isolation/10-inference-execution-boundaries.svg' | relative_url }}" title="View full-size diagram">
    <img src="{{ '/assets/images/sep-aotp-agent-isolation/10-inference-execution-boundaries.svg' | relative_url }}" alt="AOTP separates its LangChain, LangGraph, Deep Agents and Campaign Context Engine from vLLM inference on Strix Halo and the SEP execution plane. The inference API and validated execution interface have independent responsibilities." loading="lazy" />
  </a>
  <figcaption>Figure 5. Separation of architectural responsibilities. AOTP consumes model inference through a private API and requests authorized operations through SEP's execution interface. The diagram depicts the selected Thailand inference architecture; the independent execution and inference boundaries also apply to regional and dedicated-client deployments.</figcaption>
</figure>

### 5.6. SEP integration and the authoritative record

SEP and AOTP have complementary responsibilities. SEP owns the authoritative engagement state and execution evidence; AOTP consumes scoped records without creating a second engagement authority. Its contextual engine and LangGraph checkpoints retain the analytical campaign state and references to SEP evidence, rather than replacing the underlying evidence repository. Integration of the existing components with the individual-agent VM topology is an engineering acceptance milestone.

<div class="technical-table" role="region" aria-label="SEP and AOTP responsibilities" tabindex="0" markdown="1">

| Responsibility | SEP | AOTP |
| --- | --- | --- |
| Engagement identity, scope and lifecycle | Authoritative record | Consumes scoped, versioned context |
| Assessment tools and proxy evidence | Maintains engagement-local services and records | Requests authorized execution through validated interfaces |
| Campaign planning and task decomposition | Supplies objectives and constraints | Coordinates specialist reasoning and campaign state |
| Test identities and sensitive material | Maintains protected engagement context | Receives task-appropriate references or redacted material |
| Evidence and coverage | Maintains canonical observed records and reporting | Maintains context, evidence references and analytical dispositions |
| Model inference | Not an engagement management responsibility | Uses LangChain with the vLLM inference plane |
| Finding disposition | Records reviewed outcomes | Supports independent review and verification |

</div>

The output of this workflow is a defensible, independently reviewable engagement record, not the transcript of a model. The subsequent sections define its physical isolation, execution interfaces, model capacity, evidence and communications boundaries.

## 6. Selected topology: two independent layers of isolation

<figure>
  <a href="{{ '/assets/images/sep-aotp-agent-isolation/04-proposed-sep-aotp-agent-isolation.svg' | relative_url }}" title="View full-size diagram">
    <img src="{{ '/assets/images/sep-aotp-agent-isolation/04-proposed-sep-aotp-agent-isolation.svg' | relative_url }}" alt="AOTP orchestration and a shared inference service sit outside two engagement zones. Each zone has a persistent SEP service VM, individual agent VMs, a scoped broker and an evidence store. Network and evidence paths are explicitly mediated." loading="lazy" />
  </a>
  <figcaption>Figure 6. Proposed SEP and AOTP topology. Agent VMs are siblings of the persistent engagement service VM, grouped by engagement policy rather than nested inside it. Arrows show intended mediated flows, not deployed interfaces.</figcaption>
</figure>

The initial implementation design provisions agent VMs as sibling KVM guests on an authorized execution host. Each guest has an engagement-specific network and policy identity. The persistent SEP guest hosts engagement services. Agent guests contain only the tools and data required by their task, with a private container engine where the role requires one.

There is no requirement to enable nested virtualization inside an existing engagement guest. Nested microVMs are a possible later experiment, but add another virtualization layer, operational complexity and additional dependencies. Logical grouping of sibling VMs is sufficient for the initial design if network, storage, hypervisor policy and service authorization actually enforce the grouping.

AOTP's orchestrator resides outside agent-controlled guests in the reference architecture. The separate inference service processes authorized model requests without inheriting engagement target connectivity or management privileges. A narrowly defined execution broker mediates operations requiring engagement-local authority; it does not export an entire VPN, proxy daemon or credential store into every worker.

This creates three independent concerns:

* **Engagement boundary:** prevents cross-engagement access to data, credentials, networks and records.
* **Agent boundary:** constrains a single autonomous worker's kernel, runtime, storage, resources and assigned authority.
* **Service boundary:** limits what the agent can do through explicitly exposed interfaces, even when it is legitimately allowed to communicate with them.

An agent VM is not an engagement VM in miniature. Its data boundary excludes unrestricted copies of the engagement record.

## 7. The execution contract is the real control plane

Provisioning a VM establishes a place to run a task. It does not authorize the task itself.

The orchestration contract binds each task to a durable identity and a versioned authority record before execution. That record defines at minimum the engagement, task, agent role, authorized resources, permitted service operations, context version, expiry, resource budget and evidence destination.

A document-analysis task receives no target network access merely because a testing agent in the same engagement has it. A verification agent does not automatically inherit another agent's authentication session. The control plane evaluates requests to change tool privileges; modifying an agent's prompt does not change its authority.

The broker validates authority against server-side state rather than trusting claims supplied by the guest. Credentials and session handles are scoped, revocable and separated by identity. Authentication context for one test principal is not automatically available to another. Raw secrets remain inside the trusted service boundary unless the authorized worker specifically requires them.

The architecture distinguishes request acceptance from completion. A job accepted by an execution adapter is not necessarily an observed action, and an action is not necessarily a valid finding. When transport fails after dispatch, the outcome can be unknown. The platform reconciles that state against available evidence before authorizing a replay, especially for operations with side effects.

This is consistent with the operating principle of the existing SEP workflow: measurable progress is established by observed work and defensible evidence, not by the number of jobs queued or the volume of agent-generated text.

## 8. Distributed inference: why ten Strix Halo nodes rather than one GB300 workstation?

AOTP needs access to capable models for reasoning, code comprehension, structured responses and independent review. It also needs the option to use a model larger than the memory available in one inexpensive system. Merely deploying ten copies of a small model does not solve that problem. The primary engineering objective is therefore software-managed model partitioning across multiple AMD systems, alongside independent replicas for concurrent work.

The selected reference node is the Minisforum MS-S1 Max with an AMD Ryzen AI Max+ 395, 128 GB LPDDR5X, 16 CPU cores, 32 threads and 40 Radeon 8060S compute units (`gfx1151`). Minisforum specifies dual native 10GbE ports and a physical x16 expansion connector wired as PCIe 4.0 x4 for compatible expansion devices. The PCIe slot provides a credible route to 25GbE; individual NIC fit, cooling and operation remain hardware qualification requirements. [Minisforum specifications][minisforum] and [AMD platform specifications][amd-halo] are the hardware references.

### 8.1. The economic decision

The alternative was an ASUS ExpertCenter Pro ET900N G3. ASUS describes a GB300 Grace Blackwell Ultra Desktop Superchip with 748 GB coherent CPU/GPU memory and NVLink-C2C. The workstation offers a tightly integrated accelerator, a mature NVIDIA software ecosystem and much faster accelerator memory and internal connectivity. Its 748 GB comprises different physical memory tiers, not 748 GB of HBM. This is a fundamentally different architecture from ten independent APUs. See [ASUS's product announcement][asus-gb300] and [product specifications][asus-spec].

For the December 2026 Thai-market planning comparison, Minisforum Thailand lists the 128 GB MS-S1 Max at THB 110,000 and a Thai retailer lists the 2-SSD ASUS GB300 configuration at THB 4,160,000. The network line items below are engineering budget assumptions from the procurement investigation, not binding quotes. Taxes, freight, imports and stock require confirmation. [Minisforum Thailand][thai-minisforum] and [Thai retailer listing][thai-asus] are the pricing references.

<div class="technical-table" role="region" aria-label="Cluster acquisition costs" tabindex="0" markdown="1">

| Item | Four-node baseline | Ten-node target |
| --- | ---: | ---: |
| Strix Halo nodes at THB 110,000 | 440,000 | 1,100,000 |
| 16-port 25GbE switch allowance | 62,060 | 62,060 |
| 25GbE NICs at THB 2,700 (refurbished/import budget) | 10,800 | 27,000 |
| SFP28 DACs at THB 1,190 | 4,760 | 11,900 |
| **Indicative total, THB** | **517,620** | **1,200,960** |
| Aggregate installed memory | 512 GB | 1,280 GB |

</div>

The ten-node plan costs about 29% of the cited GB300 listing, a difference of approximately THB 2.96 million, while providing about 71% more aggregate installed memory. If the NIC allowance rises to THB 10,100 per system, the ten-node total becomes THB 1,274,960. These are deliberately incomplete acquisition budgets: additional SSDs, management switching, gateway interfaces, spare parts, racks, electricity, UPS capacity, cooling, maintenance and engineering time are not included. A new supported NIC and a different switch may be necessary if RDMA qualification fails.

The lower entry cost allows incremental procurement and failure isolation. The price of that flexibility is a distributed system: more components, more firmware, more failure modes and no coherent memory across machines. I selected Strix Halo as the development direction because I can fund it in stages and evaluate larger models as capacity grows. I am not claiming it is faster than GB300, cheaper for every workload or equivalent to a professionally supported turnkey workstation.

### 8.2. What a 1.28 TB cluster actually means

<div class="technical-table technical-table--wide" role="region" aria-label="Cluster memory and compute capacity" tabindex="0" markdown="1">

| Stage | Nodes | Installed memory | CPU cores / threads | Radeon compute units | Illustrative GPU-accessible budget at 96 GB/node |
| --- | ---: | ---: | ---: | ---: | ---: |
| Development | 1 | 128 GB | 16 / 32 | 40 | 96 GB |
| Partitioning pilot | 2 | 256 GB | 32 / 64 | 80 | 192 GB |
| Reference deployment | 4 | 512 GB | 64 / 128 | 160 | 384 GB |
| Expansion | 6 | 768 GB | 96 / 192 | 240 | 576 GB |
| Target | 10 | 1,280 GB | 160 / 320 | 400 | 960 GB |

</div>

Memory totals follow nominal vendor capacity labels. The 96 GB per node budget is illustrative, not a BIOS requirement or measured maximum. Each APU has its own locally shared CPU/GPU memory; separate nodes do not share a hardware-coherent address space. Runtime allocations, OS memory, weights, quantization metadata, KV caches, activations and allocator fragmentation compete for capacity. A placement can fail on its most constrained rank even when aggregate free memory appears sufficient.

For intuition, a dense 405-billion-parameter model requires approximately 202.5 GB of raw 4-bit weights or 810 GB in BF16, before overhead; a trillion parameters requires 500 GB at a nominal four bits per parameter. Mixture-of-experts (MoE) models may activate only a subset of weights per token, but the remaining experts still need to be available to the runtime. Actual quantized file sizes and peak working memory must be measured. Neither a raw weight calculation nor an aggregate memory budget demonstrates useful inference speed or task quality.

### 8.3. The 25GbE RDMA fabric

<figure>
  <a href="{{ '/assets/images/sep-aotp-agent-isolation/05-strix-halo-inference-fabric.svg' | relative_url }}" title="View full-size diagram">
    <img src="{{ '/assets/images/sep-aotp-agent-isolation/05-strix-halo-inference-fabric.svg' | relative_url }}" alt="Ten 128 GB Strix Halo nodes attached to a dedicated 25GbE SFP28 RDMA-capable switch; the first four form the initial cluster. A separate management network carries authenticated inference requests and monitoring." loading="lazy" />
  </a>
  <figcaption>Figure 7. Proposed ten-node inference fabric. Four nodes form the first major milestone. The 25GbE worker fabric is separate from the inference API, management and engagement networks.</figcaption>
</figure>

A candidate switch is MikroTik's CRS518-16XS-2XQ-RM, with sixteen SFP28 25GbE ports and two 100GbE QSFP28 ports. Ten worker links leave six SFP28 ports for expansion or approved infrastructure. A single-port SFP28 NIC such as a suitable NVIDIA/Mellanox ConnectX-4 Lx is a budget qualification candidate; it is an older product and its lifecycle, firmware, exact part number, Linux driver, cooling and bracket fit must be verified. Prefer a currently supported adapter if required for reliability or security maintenance. Short compatible passive DACs avoid separate optical modules. The [MikroTik product specification][mikrotik] and [RouterOS QoS documentation][mikrotik-qos] are the starting points, not evidence that our particular configuration has passed RDMA validation.

A 25 Gb/s port offers 3.125 GB/s theoretical throughput per direction, before framing and protocol overhead. A 10GbE port offers 1.25 GB/s. PCIe 4.0 x4 offers approximately 7.88 GB/s per direction after line encoding, before transaction overhead. A PCIe 3.0 NIC negotiating x4 has a lower theoretical ceiling of roughly 3.94 GB/s. These figures make a single 25GbE link technically plausible but do not prove line-rate application transfers. The Strix Halo reference local memory bandwidth is 256 GB/s: approximately 82 times the 25GbE wire-rate figure. A faster switch cannot remove that locality gap.

RDMA over Converged Ethernet v2 (RoCEv2) can transfer data between registered memory regions with reduced CPU and networking-stack overhead. It is not shared virtual memory and does not imply direct access to accelerator allocations. Whether transfers remain GPU-resident or require host staging is a separate runtime and driver question on this APU. The vLLM distributed configuration uses RCCL for applicable ROCm collective operations. NIC-level RoCEv2 support does not establish that the selected RCCL transport uses RDMA or accesses GPU allocations directly. Qualification records the actual selected transport and measures the resulting end-to-end workload behavior.

Before selecting the final switch, validate the exact hardware and firmware support for traffic classification, queue isolation, priority flow control (PFC), explicit congestion notification (ECN) where supported and the intended congestion-control implementation. PFC is not a universal requirement for every RoCE deployment; a lossless or lossy design must be evaluated end to end. Indiscriminately enabling pause frames can cause head-of-line blocking and congestion propagation. Measure packet drops, pause behavior, retransmission, latency distribution and sustained workload throughput under load, not simply interface link speed.

Three network domains remain distinct: trusted management and model API ingress, the private worker-to-worker fabric, and engagement-specific execution egress. The RDMA subnet contains only trusted inference participants. It is not routed to target networks, untrusted agent guests, the public Internet or the mail platform. Neither an Ethernet VLAN nor RDMA provides application authorization. A separate authenticated gateway mediates model requests; the AOTP control plane cannot expose raw distributed worker protocols to agents. A single switch is a failure domain; redundant switches and links are future work if availability requires them.

### 8.4. Inference software and vendor evidence

<div class="technical-table" role="region" aria-label="Inference software and qualification boundaries" tabindex="0" markdown="1">

| Layer | Selected architecture / qualification candidate | Qualification boundary |
| --- | --- | --- |
| Node OS | Ubuntu 24.04 LTS or a Linux release supported by the pinned ROCm stack | Validate selected OEM hardware and kernel |
| Accelerator | ROCm, HIP, Radeon `gfx1151` | Match driver, libraries and firmware |
| Sole serving engine | vLLM with ROCm/PyTorch | Model support, quantization, tool calling, structured outputs and concurrency |
| Distributed execution | vLLM pipeline/tensor parallelism, Ray as appropriate, RCCL | Verify actual transport, rank topology, collectives and memory |
| Northbound interface | Authenticated OpenAI-compatible API via AOTP provider adapter | Versioned capability contract; no assumed API parity |

</div>

AMD's [four-node RCCL playbook][amd-rccl4] documents a vLLM deployment using Qwen3.5-397B-A17B, ROCm, Ray and RCCL. This is the applicable vendor reference for the selected architecture. The published configuration establishes a four-node reference point, not independently replicated AOTP performance and not proof of ten-node RoCEv2 operation. The model, accelerator memory allocation, runtime versions, partition topology and network transport remain explicit qualification variables.

The acceptance program reproduces the applicable vLLM reference and measures long-context processing, decode performance, concurrency, structured-output quality and model placement. It establishes whether the selected Minisforum hardware, RDMA NICs, switch and runtime satisfy AOTP's workload requirements. No alternative serving engine forms part of the deployment design.

### 8.5. Dynamic model placement and concurrency

<figure>
  <a href="{{ '/assets/images/sep-aotp-agent-isolation/06-model-placement.svg' | relative_url }}" title="View full-size diagram">
    <img src="{{ '/assets/images/sep-aotp-agent-isolation/06-model-placement.svg' | relative_url }}" alt="Four illustrative allocation patterns for ten inference nodes: one model across ten, an eight-node model and two specialists, two four-node models and two specialist replicas, and ten independent replicas." loading="lazy" />
  </a>
  <figcaption>Figure 8. Intended placement modes. Each cell is a 128 GB node, not a single unified GPU. Supported partition counts depend on the model and runtime; these modes are scheduling objectives.</figcaption>
</figure>

Pipeline parallelism distributes successive model stages, whereas tensor parallelism divides operations within layers and can require frequent collectives. MoE expert parallelism introduces its own routing and communication patterns. All are candidates only where the selected engine and model support the topology. With Ethernet, begin by measuring layer/stage partitioning and compare it with available tensor-parallel options. The largest feasible partition is not necessarily the fastest. A model that fits on four nodes may deliver better service than the same model on ten.

AOTP's model-placement contract inventories qualified model deployments, capability and data-classification constraints, measured memory budgets, latency, throughput, concurrency and health. It preferentially routes work to warm deployments, reserves capacity for interactive review and drains active requests before changing placement. Loading hundreds of gigabytes of weights incurs a material cost; per-task model migration is not an efficient scheduler design. The model registry records immutable artifact digests, licenses, tokenizer versions, runtime compatibility and evaluation results.

The inference gateway provides authentication, authorization, request IDs, deadlines, bounded queues, quotas and admission control as defined interface requirements. Model routing and telemetry confer no network or tool privileges on the model. The agentic application selects the smallest qualified model that satisfies the task and reserves larger distributed models for reasoning tasks that justify their cost. End-to-end time to a useful reviewed result is the governing measure, not tokens per second in isolation.

Shared inference does not imply shared trust. Request context, caches, logs, embeddings and output retention must respect engagement policy. Disable cross-tenant cache reuse unless independently qualified; allocate dedicated deployments or physical nodes when classification requires. No model worker receives unrestricted access to the assessment target, source repositories, credentials, mail stores or hypervisor APIs. A model response is untrusted data until the relevant application boundary accepts it.

### 8.6. Four independent physical clusters: regional deployment roadmap, Q2 to Q3 2027

The infrastructure strategy for Black Bag Security is not a single international cluster. It is four independently deployed physical compute clusters, each with its own execution and inference infrastructure, regional data boundary and operational lifecycle. In this article, SEP+* denotes the integrated SEP, AOTP, OSMAP and openbsd-mailstack architecture. The shorthand describes the platform as a whole, not a new product or a requirement to colocate mail services on accelerator nodes.

The ten-node Strix Halo configuration and dedicated 25GbE RDMA fabric define the target architecture for the Thailand residential, non-destructive research and development laboratory. The laboratory's mandate is qualification of model partitioning, inference performance, agent isolation, evidence integrity and platform changes against synthetic or otherwise authorized, controlled test environments. It is not the default execution or inference destination for overseas client engagements. Ten-node operation remains a staged engineering milestone.

The regional deployment schedule covers Q2 and Q3 2027 (April through September) and specifies three additional, physically independent client-serving clusters in Ottawa, Virginia and Bern. Canadian and US Black Bag Security clients receive initial rollout priority. Each regional cluster has its own local deployment and qualification process; the Thailand cluster is neither its remote GPU backend nor its failover resource.

<div class="technical-table" role="region" aria-label="Independent physical clusters and regional service allocation" tabindex="0" markdown="1">

| Cluster | Physical location | Service population | Infrastructure role |
| --- | --- | --- | --- |
| TH | Thailand, residential laboratory | Internal R&D | Non-destructive qualification; target ten Strix Halo nodes and local 25GbE RDMA fabric |
| CA | Ottawa, Ontario, Canada | Canadian clients | Independent Canadian SEP+* cluster; priority rollout |
| US | Virginia, United States | US clients | Independent US SEP+* cluster; priority rollout; existing ASUS GB300 reserved for US client workloads |
| EU service region | Bern, Switzerland (CH) | European clients | Independent European-client SEP+* cluster located in Switzerland |

</div>

<figure>
  <a href="{{ '/assets/images/sep-aotp-agent-isolation/08-regional-cluster-isolation.svg' | relative_url }}" title="View full-size diagram">
    <img src="{{ '/assets/images/sep-aotp-agent-isolation/08-regional-cluster-isolation.svg' | relative_url }}" alt="Four physically independent clusters in Thailand, Ottawa, Virginia and Bern. Each has its own local compute, execution, evidence and communication domains. Virginia includes US-reserved GB300 hardware. A separate dedicated client cluster is an additional option, not a tenant of a shared regional compute pool. No shared cross-region inference or evidence path is depicted." loading="lazy" />
  </a>
  <figcaption>Figure 9. Four independent physical clusters and the optional dedicated-client deployment model. The common SEP+* architecture is replicated, not its client data or runtime authority. Regional node counts and fabric designs remain subject to local engineering qualification.</figcaption>
</figure>

Strix Halo is the selected economical research platform, not a mandatory hardware specification for every region. Each regional bill of materials, vLLM runtime configuration, network capacity and resilience design follows its own workload and acceptance criteria. The existing ASUS ExpertCenter Pro ET900N G3 GB300 hardware is reserved for US client workloads in Virginia, not for Thailand, Canadian or European inference jobs. It is outside the Thailand acquisition budget.

The regional cluster specification assigns each location its own local inference gateway and model workers, isolated SEP execution hosts, engagement-specific evidence repositories, AOTP orchestration and distinct communications services. Identities, secrets, encryption keys, model-context and cache policies, administrative access, telemetry, backups, recovery procedures and disclosure paths have independent scope. A regional fabric is a local interconnect, not an extension of the Thailand RDMA network. The design excludes cross-region model sharding, a shared runtime control plane, a common client evidence store and automatic cross-border failover. Controlled release processes distribute reviewed source code, approved model artifacts and sanitized engineering knowledge; client material is excluded.

The service allocation is explicit: Ottawa serves Canadian engagements, Virginia serves US engagements, and Bern serves European engagements. Bern is a Swiss location serving European clients, not an EU-hosted facility. Onboarding requires review of client-specific jurisdictional and contractual requirements. Cross-border processing, including support and recovery, requires explicit authorization and is disabled by default in the design. These assignments define the deployment policy; they do not establish completed facilities, certified compliance or guaranteed data residency.

### 8.7. Dedicated client clusters: physical isolation beyond regional tenancy

Regional placement addresses geography; it does not, by itself, satisfy every client's isolation requirements. Black Bag Security's deployment model includes a physically dedicated SEP+* cluster for clients requiring exclusive infrastructure. This option reflects an existing US client's request for dedicated infrastructure and complete data isolation; delivery of that client's installation is not established here.

The dedicated-client specification provides exclusive physical compute and inference nodes, a dedicated inference fabric, separate execution and management infrastructure, independent evidence and storage services, and a separately scoped OSMAP and openbsd-mailstack communications environment. It is not a virtual machine or isolated namespace on a shared regional inference worker. AOTP schedules only within the client's authorized resource pool. The specification prohibits sharing model execution, caches, vector indexes, logs, credentials, evidence or backups with other clients. The client and Black Bag Security agree on physical location, administrative access, key custody, retention, recovery and operational responsibilities before deployment.

<div class="technical-table" role="region" aria-label="Regional and dedicated client deployment comparison" tabindex="0" markdown="1">

| Boundary | Regional service cluster | Dedicated client cluster |
| --- | --- | --- |
| Physical compute and inference | Local regional infrastructure with engagement isolation | Exclusive to one client |
| Inference network | Regional fabric; scoped workload access | Dedicated fabric and inference endpoint |
| Execution and orchestration | Engagement-scoped VMs, brokers and job authority | Client-exclusive execution infrastructure and orchestration authority |
| Data and evidence | Engagement-separated stores and access policies | Dedicated storage, keys, evidence, context and backup boundary |
| Communications | Regionally hosted, appropriately scoped correspondence | Dedicated communications service and client-specific custody |
| Recovery and administration | Regional policy and approved administrators | Client-agreed recovery, key custody and administrative boundary |

</div>

Complete data isolation is the dedicated-cluster design objective, not an unconditional assurance claim. Physical exclusivity does not eliminate exposure through privileged administration, software supply chains, public network transit, external disclosure recipients or improperly configured backups. Acceptance requires evidence that unauthorized cross-client and cross-region data paths are blocked in the qualified configuration, including failure and recovery conditions. Mail addressed to authorized external recipients necessarily crosses the local communications boundary; that disclosure remains deliberate and reviewable. The design prohibits automatic fallback to a shared inference service or another client's infrastructure.

This gives clients a meaningful choice between engagement isolation on an appropriate regional cluster and a fully dedicated physical infrastructure deployment. It preserves the same architecture and evidence standard while allowing the deployment boundary to match the client's requirements.

## 9. Evidence must outlive the worker

Disposable execution environments are valuable only if the work does not disappear with them.

SEP owns the durable engagement record. The AOTP integration contract submits structured candidate observations, execution references and review requests to that record. The evidence-ingestion interface validates identity and metadata, preserves original observations where permitted and stores derived interpretations separately.

A defensible record links the engagement, task, attempt, actor, context version, tool version, timestamps, outcome and artifact digest. When an HTTP observation is mediated by ZAP, a correlation reference links the worker's request to the independently recorded proxy event. The engagement's data policy governs sensitive headers, credentials and response content; an unrestricted agent transcript is not an evidence destination.

A hash establishes integrity relative to a known digest; it does not establish the truth of an observation or prove that a test was authorized. Independent observation, controlled evidence retention and review remain necessary. Similarly, a VM snapshot is useful for recovery but is not a substitute for an external evidence record. It may contain secrets and transient state, and restoring it may reintroduce expired authority.

The recovery contract permits agent failure, replacement and disposal without loss of the evidence required for review. A resumed task obtains fresh authority rather than silently restoring privileges from a snapshot.

### A practical engineering result: recovery without re-execution

A recent SEP HTTP2ZAP maintenance report provides a concrete example of this design requirement. A multi-megabyte historical proxy response was reconciled under its original operation identity after a stalled artifact transfer. The bridge resumed the upload and the broker accepted journaled completion after verifying all chunks and the final digest, without repeating the original proxy operation. A subsequent historical-response retrieval succeeded with the client VPN still connected, even though guest SSH was unavailable. The engineering report also recorded a passing automated bridge regression suite.

These are reported operational observations, not an independently reproduced benchmark, and they do not establish sustained multi-agent live execution or completion of an assessment. The relevant pattern is the separation of operation identity from transport attempts. An inference request, agent task and externally observable tool operation each need their own durable identity. A transport retry must not silently become a second side-effecting action. An uncertain operation remains uncertain until reconciled against authoritative evidence.

This is the complement to individual VM isolation: Docker's example explains where an agent executes; SEP's broker pattern explains how an operation remains attributable and recoverable even when a worker or transport fails. The AOTP integration contract adopts that principle and retains SEP as the single evidence authority.

## 10. The communication plane: OSMAP and openbsd-mailstack

A security assessment does not end when a model produces an observation. Findings require review, responsible disclosure, correspondence, remediation clarification and closure. Those communications need their own trust boundary, independent of the target-facing agent and the inference fabric.

[OSMAP][osmap] is the OpenBSD Secure Mail Access Platform, a security-focused Rust webmail application with server-rendered interfaces and narrowly scoped local helpers. Its public repository documents password-plus-TOTP authentication, message and draft workflows, an outbox with recovery controls, OpenPGP operations through GPGME/GnuPG helpers, sanitized HTML rendering and OpenBSD confinement. The companion [openbsd-mailstack][mailstack] provides the operator-oriented OpenBSD mail-platform framework built around Postfix, Dovecot, nginx-related web integration, Rspamd, PF and other supporting services. These repositories describe bounded acceptance and ongoing development; they do not establish that either is a fully qualified universal mail product.

<figure>
  <a href="{{ '/assets/images/sep-aotp-agent-isolation/07-integrated-platform.svg' | relative_url }}" title="View full-size diagram">
    <img src="{{ '/assets/images/sep-aotp-agent-isolation/07-integrated-platform.svg' | relative_url }}" alt="Human reviewers and AOTP orchestrator coordinate isolated SEP engagement and agent VMs. An authenticated inference gateway connects to the ten-node 25GbE fabric. Engagement-authorized correspondence flows through a scoped signing and submission boundary to OSMAP and openbsd-mailstack, then to assigned stakeholders or designated program channels." loading="lazy" />
  </a>
  <figcaption>Figure 10. Proposed end-to-end system. Inference, execution, evidence and communications are distinct trust domains; SEP enables agentic correspondence under engagement-specific authority; the integrated mail interface preserves separate key custody and recipient policy.</figcaption>
</figure>

### 10.1. Agentic correspondence is an operational SEP capability

Black Bag Security treats communication as part of engagement delivery, not an administrative task performed after testing. SEP supports agentic correspondence for awarded engagements using an engagement-specific OpenPGP signing identity and the assigned stakeholder distribution lists. AOTP contributes structured analysis and report preparation; SEP binds correspondence to the engagement, its authoritative record and its communication policy. The authority to communicate derives from the awarded engagement and its designated recipients, not from the model's discretion.

Routine authorized correspondence operates within standing engagement authority. It does not require a new human release decision for every message. The operator remains accountable for the engagement, while escalation and exceptional disclosure follow the applicable engagement policy. The model does not create its own recipient authority or expand the contractual scope.

### 10.2. Engagement communication lifecycle

<div class="technical-table" role="region" aria-label="SEP engagement correspondence lifecycle" tabindex="0" markdown="1">

| Communication | Trigger | Required content |
| --- | --- | --- |
| Daily itinerary and pre-flight | Start of the assessment day | Planned objectives, readiness, dependencies, expected activities and material constraints |
| Daily progress report | Daily reporting cadence | Completed and outstanding work, observed results, coverage, blockers and next objectives |
| Vulnerability disclosure (VDP) email | Verified finding above Medium severity, subject to engagement disclosure terms | Finding, severity, substantiated impact, a custom-crafted proof of concept (PoC), evidence references and remediation guidance |
| Ad hoc engagement update | Material operational or assessment event | Concise status, impact on delivery, required stakeholder action and revised expectations |
| Final engagement report | Assessment closeout | Scope, methodology, verified findings, evidence, coverage, limitations and remediation recommendations |
| Post-retest report | Completion of authorized remediation verification | Original finding reference, fix-verification evidence, residual risk and retest disposition |

</div>

The above-Medium VDP threshold means High and Critical findings on the conventional five-level severity scale. It defines the expedited disclosure correspondence trigger, not the minimum threshold for evidence preservation or technical reporting. A custom PoC substantiates and demonstrates the verified vulnerability and its impact for authorized recipients; its contents derive from the actual assessment evidence and remain within the engagement's disclosure and data-handling conditions. A model-generated assertion alone is insufficient. The final report and retest record retain the relevant evidence and dispositions irrespective of whether the expedited disclosure trigger applies.

### 10.3. Engagement identity, delivery and accountability

The communications architecture binds each message to its originating engagement, its OpenPGP signing identity, its intended stakeholder distribution list and its supporting engagement records. SEP maintains the authoritative communication record; OSMAP provides the protected operator-facing mail interface, while openbsd-mailstack supplies the underlying mail delivery and storage infrastructure. The integrated reference design specifies an engagement-scoped signing and submission interface, not unrestricted access to an operator's personal mailbox or private signing keys. The SEP correspondence capability is existing functionality; direct integration with the companion mail projects remains a distinct integration and acceptance milestone.

The submission boundary verifies the engagement identity, recipient policy and applicable disclosure conditions. The design records message identity, classification, evidence references, signing identity, submission outcome and subsequent delivery or failure information when available. A signed message establishes integrity and authenticates the signing key when independently trusted; signing alone does not encrypt its contents or prove delivery. Confidential material uses the agreed protection and recipient verification policy. SMTP envelope metadata and subject confidentiality remain separate considerations. The signing and submission service retains key custody outside disposable agent workspaces, and its authority does not extend to other engagements. These are interface requirements for the integrated design, rather than claims that every connector or recovery path has already been qualified.

Incoming messages, links and attachments remain untrusted inputs. OSMAP's sanitized rendering is not phishing detection or attachment malware scanning. A signed reply does not alter the engagement scope by itself. A scope amendment enters the authoritative engagement record through its established authorization process.

### 10.4. Disclosure channels and regional separation

For awarded engagements and in-house security teams, the assigned stakeholder distribution lists define the authorized correspondence audience. For authorized bug bounty programs, the program's disclosure terms determine whether email or an official reporting portal is the permitted channel. SEP records the corresponding submission and follow-up without assuming that email is permitted for every program. Each regional or dedicated-client deployment retains its own communication identity, data custody and disclosure policy. AOTP model workers do not acquire mail authority merely by participating in inference; agentic communication proceeds through the SEP engagement-scoped interface.

## 11. An end-to-end operating model for authorized security work

The platform's defined users are authorized internal security assessment teams, contracted practitioners and researchers participating in programs that explicitly permit their assessment methods. Its purpose is improved assessment quality and remediation, not indiscriminate action against Internet assets.

<div class="technical-table" role="region" aria-label="Authorized assessment lifecycle" tabindex="0" markdown="1">

| Lifecycle | Responsible component | Required output |
| --- | --- | --- |
| Intake and scope | SEP and accountable operator | Versioned authorization, asset boundaries, data-handling rules and exclusions |
| Planning | AOTP / Deep Agents / LangChain with vLLM | Reviewable work packages and bounded task identities |
| Workspace provisioning | SEP / KVM / Docker | Engagement-local services and individual agent workspaces |
| Analysis and assessment | Assigned agents and approved tool interfaces | Correlated observations, not unreviewed vulnerability claims |
| Evidence reconciliation | SEP broker and persistent record | Verified artifacts, disposition of incomplete or uncertain operations |
| Independent review | Analyst, AOTP review assistance | Confirmed or rejected observations, reproducibility and impact review |
| Remediation and retest | SEP and authorized engineering team | Reviewed remediation record and verification evidence |
| Disclosure and correspondence | SEP agentic correspondence; OSMAP and openbsd-mailstack integration | Engagement-signed messages or permitted program submissions, evidence references and delivery/follow-up record |
| Closure | SEP | Evidence package, remaining limitations, retention and deletion actions |

</div>

For corporate application security teams, the operating model covers code review, configuration assessment, test-environment verification and remediation review within an explicitly assigned application portfolio. For an authorized bug bounty participant, each program is a separate engagement with its own versioned policy, permitted methods, data-handling restrictions and reporting channel. Program rules determine whether automated testing is permitted, impose applicable rate and asset restrictions, and define cessation requirements on encountering sensitive data. These are hard admission constraints, not suggestions for a model to reinterpret. Unknown or ambiguous authorization is resolved outside the agent before the affected operation proceeds.

Specialist agents need sufficient technical freedom to analyze evidence and propose improvements within their assigned work. That does not require sharing credentials, allowing access to adjacent engagements or granting authority to provision arbitrary external infrastructure. The control plane enforces resource, access and scope limits; the review process checks the correctness and impact of findings. The model cannot approve its own expansion of authority. SEP authorizes agentic correspondence through the engagement-defined identity, recipients and disclosure conditions, including routine reporting and qualifying VDP notifications.

The useful measure of the platform is not the number of agents or the size of a model. It is whether authorized teams can achieve repeatable assessment coverage, reduce false positives, provide reliable evidence, communicate findings responsibly and verify remediation without losing the ability to explain what happened. These same properties support both internal security engineering and responsible vulnerability research.

## 12. Isolation has a cost: measure its value

Virtualization introduces resource and operational overhead: guest memory, kernel and image maintenance, boot latency, storage, image distribution, monitoring, and more complex networking. A microVM may improve lifecycle efficiency, but these costs do not disappear.

The initial implementation retains the existing KVM/libvirt infrastructure rather than selecting a new VMM on the strength of a product announcement. It starts with a small number of isolated workers and a reproducible minimal guest image. Private container daemons serve only roles requiring them. Admission control reserves resources for persistent SEP services, the host and evidence collection before admitting additional workers.

<div class="technical-table" role="region" aria-label="Workload execution models" tabindex="0" markdown="1">

| Workload | Appropriate initial execution model |
| --- | --- |
| Fixed-function, non-privileged document transformation | Hardened container in the appropriate trust domain |
| Agent with arbitrary shell or dependency installation | Dedicated agent VM |
| Agent that builds and starts containers | Dedicated agent VM with private Docker Engine |
| Engagement proxy, state and evidence services | Persistent engagement VM with restricted service identities |
| Model inference | Dedicated inference service or isolated per-engagement service when required |
| Host management and provisioning | Trusted control plane, never exposed as an unrestricted agent tool |

</div>

The aim is not to create the greatest possible number of virtual machines. It is to place the strongest practical boundary around the workloads that need it, without turning legitimate engineering into a sequence of avoidable interruptions.

Engineering evaluation measures resource utilization and useful throughput together. The pilot records VM readiness latency, memory use, disk growth, inference queue latency, request correlation completeness, evidence ingestion delay, recovery time, confirmed coverage and duplicate work. Equivalent tasks provide the comparison against the current engagement-only arrangement. Architecture diagrams alone establish neither performance nor security improvements.

## 13. A validation plan before adoption

Initial evaluation takes place in synthetic environments using disposable data, independently of live engagements. The following requirements define the acceptance contract, not completed test results.

<div class="technical-table" role="region" aria-label="Security boundary acceptance criteria" tabindex="0" markdown="1">

| Boundary | Required observation |
| --- | --- |
| Guest and hypervisor | Agent guest cannot access unauthorized host devices, files or management interfaces through its configured channels. |
| Container engine | Agent can manage its own Docker workloads without access to a different guest's or the physical host's daemon. |
| Engagement separation | Agent cannot reach another engagement's services, data, credentials or evidence namespace. |
| Network | Default-deny policy blocks unapproved paths, including alternate egress routes; approved paths remain functional. |
| Broker authority | Expired, revoked, wrong-engagement and wrong-role requests are rejected before execution. |
| Session ownership | Synthetic test identities remain separate; a session reference cannot be exchanged across unauthorized tasks or principals. |
| Inference | Requests, outputs, logs, context and caches do not cross tenant policy boundaries. |
| Evidence | An independently observed test record survives worker failure, duplicate submission, restart and disposal. |
| Recovery | Restored or replacement workers receive valid new authority without silently replaying uncertain operations. |
| Resource isolation | Bounded resource exhaustion in one worker does not prevent the engagement's critical evidence and control services from operating. |
| Host integrations | Shared mounts, MCP/tool bridges and provisioning interfaces cannot grant authority outside the assigned task. |

</div>

### Staged cluster acceptance

<div class="technical-table" role="region" aria-label="Engineering milestones" tabindex="0" markdown="1">

| Milestone | Required engineering evidence |
| --- | --- |
| One node | Qualify model quality on representative synthetic tasks, tool-call schema fidelity, peak memory, prompt processing, generation and sustained thermals. |
| Two nodes | Demonstrate TCP and RoCEv2 separately using the intended NICs; confirm negotiated transport, effective throughput, p95 latency, CPU overhead, stability and actual distributed model results. |
| Four nodes | Reproduce the applicable AMD reference model, compare sharding with independent replicas, measure long-context latency, useful concurrent throughput and task quality. |
| Six to ten nodes | Prove supported partition topology, performance under contention, failure detection and bounded recovery; verify placement and tenant separation under representative loads. |
| Integrated workflow | Verify engagement-to-engine selection, rejection of missing or incompatible profiles, pinned methodology across checkpoint/resumption, domain-specific coverage, context provenance, typed proposals, specialist context separation, evidence recovery, scoped agent identity, model isolation, engagement-specific signing and stakeholder recipient enforcement, VDP evidence and PoC requirements, authorized mail/portal submission and delivery reconciliation, retention and recovery in a synthetic engagement. |

</div>

Buy additional nodes only after the previous stage meets measured acceptance thresholds set before the test. Benchmark with fixed model digests, context sizes, output lengths, concurrent sessions and task suites; record driver, firmware, NIC, switch and runtime versions. Record both prefill and decode, p50/p95 latency, tokens per second per request and in aggregate, power at the wall, task quality and cost per accepted result. Include network and collective measurements plus sustained-load and worker-loss tests. A switched ten-node fabric does not guarantee that a failed rank can be replaced without reloading a distributed model. Treat loss of a shard as service interruption unless the runtime proves otherwise. Provision sufficient UPS and controlled shutdown capacity for the measured combined draw, not just APU TDP.

Negative tests demonstrate that particular attempted paths were denied under a defined configuration. They do not prove the absence of all possible escapes. Maintain a documented threat model, patch policy and vulnerability response process for the hypervisor, host kernel, guest images, container runtimes and all brokers.

The relevant reference points include Docker's published security model, the [Linux KVM documentation][kvm], [libvirt's QEMU driver documentation][libvirt-qemu] and the [OWASP Web Security Testing Guide][wstg] for WebAppSec methodology. Other assessment domains use their assigned methodology and acceptance criteria. These acceptance criteria are platform engineering requirements, not claims of conformance to those projects or standards.

## 14. Closing thesis

Docker's microVM architecture is a useful example of an industry shift in thinking about autonomous execution. The industry does not need to abandon containers to give agents stronger isolation. It needs to put container authority behind an appropriate boundary.

SEP establishes the engagement as a unit of separation. AOTP introduces a second unit of isolation in the selected architecture: the individual autonomous participant.

The governing principle is least privilege: each participant receives only the authority necessary for its assigned work. Infrastructure and narrowly defined service interfaces enforce that boundary, not the model's judgment about its permissions.

The existing SEP design is the foundation. AOTP uses LangChain, LangGraph, Deep Agents and its engagement-selected Campaign Context Engine for orchestration and specialist reasoning; vLLM is the sole inference-serving engine; isolated agent VMs define the controlled execution boundary; the ten-node Strix Halo fabric is the selected route to affordable distributed model capacity where data policies permit. SEP retains the authoritative evidence and reporting record. SEP provides engagement-authorized agentic correspondence; OSMAP and openbsd-mailstack define its distinct protected communications integration.

The deployment architecture specifies four physically independent clusters and a separate single-client deployment model for clients requiring that boundary. Shared engineering standards do not imply shared execution authority, inference resources or client data. The regional schedule and qualification requirements establish the conditions for operational acceptance.

The architecture is successful when an agent can exercise substantial professional and technical freedom within its authorized workspace, while an independent reviewer can still determine what happened, why it happened, what evidence supports the result and which boundaries remained intact.

Isolate the engagement. Isolate the agent. Scale inference independently. Keep authority and evidence outside the disposable worker. Bind agentic correspondence to accountable engagement authority.

## References and further reading

* Docker, [Why MicroVMs: The Architecture Behind Docker Sandboxes][docker-microvms], April 16, 2026.
* Docker, [Docker Sandboxes: Architecture][docker-architecture] and [Isolation layers][docker-isolation]. Local sandbox documentation, consulted December 10, 2026.
* Docker, [Docker Engine security][docker-engine-security] and [MCP gateway][docker-mcp].
* Linux kernel project, [Kernel-based Virtual Machine documentation][kvm].
* libvirt project, [QEMU/KVM driver documentation][libvirt-qemu].
* OWASP Foundation, [Web Security Testing Guide, version 4.2][wstg], for WebAppSec; [Mobile Application Security Testing Guide][mastg] and [Mobile Application Security Verification Standard][masvs], for mobile application security.
* NIST, [SP 800-115: Technical Guide to Information Security Testing and Assessment][nist115], September 2008, as a general technical assessment reference.
* unattributed, [Controlled Agentic Offensive Security for AWS-Hosted Systems: Series Overview](https://github.com/unattributed/unattributed.github.io/blob/main/_posts/2026-06-29-controlled-agentic-offensive-security-series-overview.md), June 29, 2026.

* AMD, [Ryzen AI Halo developer platform][amd-halo], [Ryzen AI Max+ 395 specifications][amd-395], [ROCm Ryzen compatibility][amd-rocm], [vLLM on ROCm][amd-vllm] and [RCCL documentation][rccl].
* vLLM project, [GPU installation][vllm-gpu] and [Parallelism and Scaling][vllm-scale].
* LangChain, [Structured output][lc-structured], [Deep Agents overview][lc-deep], [Subagents][lc-subagents], [LangGraph persistence][lg-persistence] and [Interrupts][lg-interrupts].

* AMD, [Four-node RCCL playbook][amd-rccl4].
* Minisforum, [MS-S1 Max specifications][minisforum]; ASUS, [GB300 workstation announcement][asus-gb300] and [specifications][asus-spec].
* MikroTik, [CRS518 switch specifications][mikrotik] and [RouterOS QoS documentation][mikrotik-qos].
* unattributed, [OSMAP source and project status][osmap] and [openbsd-mailstack source and documentation][mailstack].
* Pricing snapshots: [Minisforum Thailand][thai-minisforum] and [Thai retailer listing][thai-asus], consulted December 10, 2026. Retailer prices are secondary commercial evidence; vendor specifications remain authoritative for hardware capabilities.

All diagrams are original conceptual illustrations prepared for this article. Figure 2 draws on Docker's published local sandbox architecture; Figure 3 describes current SEP engagement isolation; Figure 4 describes AOTP’s logical workflow; Figure 5 distinguishes the inference and execution planes; Figure 6 describes the selected integration topology. Figures 7 and 8 describe the target inference fabric and model placement modes; Figure 9 defines regional and dedicated-client boundaries; Figure 10 describes the communications integration. None is a vendor product screenshot or proof of completed deployment or validated security properties.

[docker-microvms]: https://www.docker.com/blog/why-microvms-the-architecture-behind-docker-sandboxes/
[docker-architecture]: https://docs.docker.com/ai/sandboxes/architecture/
[docker-isolation]: https://docs.docker.com/ai/sandboxes/security/isolation/
[docker-engine-security]: https://docs.docker.com/engine/security/
[docker-mcp]: https://docs.docker.com/ai/sandboxes/mcp-gateway/
[kvm]: https://docs.kernel.org/virt/kvm/index.html
[libvirt-qemu]: https://libvirt.org/drvqemu.html
[wstg]: https://owasp.org/www-project-web-security-testing-guide/v42/
[mastg]: https://mas.owasp.org/MASTG/
[masvs]: https://mas.owasp.org/MASVS/
[nist115]: https://csrc.nist.gov/pubs/sp/800/115/final

[amd-halo]: https://www.amd.com/en/products/processors/desktops/ryzen/ryzen-ai-halo/ryzen-ai-max-plus-395.html
[amd-395]: https://www.amd.com/en/products/processors/laptop/ryzen/ryzen-ai-300-series/amd-ryzen-ai-max-plus-395.html
[amd-rocm]: https://rocm.docs.amd.com/projects/radeon-ryzen/en/docs-7.2.1/docs/compatibility/compatibilityryz/native_linux/native_linux_compatibility.html
[amd-vllm]: https://rocm.docs.amd.com/projects/ai-ecosystem/en/latest/inference/vllm.html
[rccl]: https://rocm.docs.amd.com/projects/rccl/en/latest/
[vllm-gpu]: https://docs.vllm.ai/en/stable/getting_started/installation/gpu/index.html
[vllm-scale]: https://docs.vllm.ai/en/stable/serving/parallelism_scaling/

[amd-rccl4]: https://developer.amd.com/playbooks/clustering-rccl-4-node/
[minisforum]: https://store.minisforum.com/products/minisforum-ms-s1-max-mini-pc
[asus-gb300]: https://www.asus.com/us/business/resources/news/expertcenter-pro-et900n/
[asus-spec]: https://www.asus.com/uk/displays-desktops/workstations/performance/expertcenter-pro-et900n-g3/
[mikrotik]: https://mikrotik.com/product/crs518_16xs_2xq
[mikrotik-qos]: https://help.mikrotik.com/docs/spaces/ROS/pages/189497483/Quality%20of%20Service
[osmap]: https://github.com/unattributed/OSMAP
[mailstack]: https://github.com/unattributed/openbsd-mailstack
[thai-minisforum]: https://minisforumthailand.com/
[thai-asus]: https://www.bnn.in.th/en/p?atnct1=f387624df552cea2f369918c5e1e12bc&atnct2=db04984e7e7a9115ba31b061b489182b&atnct3=oZeC7008zw3001bjl&in_stock=true&page=1&psn=61617&sort_by=price_desc

[lc-structured]: https://docs.langchain.com/oss/python/langchain/structured-output
[lc-deep]: https://docs.langchain.com/oss/python/deepagents/overview
[lc-subagents]: https://docs.langchain.com/oss/python/deepagents/subagents
[lg-persistence]: https://docs.langchain.com/oss/python/langgraph/persistence
[lg-interrupts]: https://docs.langchain.com/oss/python/langgraph/interrupts
[vllm-api]: https://docs.vllm.ai/en/stable/serving/openai_compatible_server/
