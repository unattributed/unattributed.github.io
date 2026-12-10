---
layout: sep-aotp-technical
title: "Building a Distributed Agentic Offensive Security Platform: SEP, AOTP and a Ten-Node Strix Halo RDMA Fabric"
date: 2026-12-10
author: unattributed
categories: [ai-security, security-architecture, security-engineering, offensive-security, infrastructure, self-hosting]
tags: [sep, aotp, agentic-security, ai-agents, agentic-orchestration, docker, microvm, kvm, libvirt, isolation, evidence-driven-engineering, local-inference, strix-halo, amd, rocm, vllm, langchain, langgraph, deep-agents, contextual-engine, distributed-inference, 25gbe, rdma, roce-v2, osmap, openbsd, responsible-disclosure]
description: "How existing SEP client isolation, AOTP's agentic architecture and a proposed ten-node AMD Strix Halo inference cluster fit together, with practical engineering trade-offs, acquisition costs and regional deployment plans."
excerpt: "SEP has isolated client storage from the beginning. The next challenge is giving individual AI agents their own execution environments while keeping client data, assessment evidence and model inference properly separated. Here is how I intend to build it."
robots: index,follow
draft: false
---

When I started developing the Security Engagement Platform (SEP), the immediate problem had very little to do with artificial intelligence. I needed an environment in which I could conduct security assessments for different clients without mixing their data, tools or engagement records. Isolated storage has been part of SEP since the beginning.

Black Bag Security already serves an established client base through secure connections to regional servers, with client data kept in isolated storage. As I continue developing the Agentic Offensive Testing Platform (AOTP), I want to build on that infrastructure, not compromise the separation it already provides.

As I've moved more of the assessment workflow into isolated virtual machines and introduced AI-assisted analysis, another problem has become increasingly apparent. A virtual machine for each engagement is an effective way to separate clients, but what happens when several autonomous agents begin working inside the same engagement? They may have different responsibilities, different access requirements and very different reasons for using the same underlying tools.

I've also been looking closely at the economics of running larger models on hardware I can actually procure. The price of a high-memory NVIDIA workstation makes it a difficult proposition for a research environment that needs to grow gradually. AMD's Ryzen AI Max+ platform offers another route, provided I'm willing to deal with the engineering problems that come with distributed inference.

Those two problems are the subject of this article: individual agent isolation and affordable local inference. They are related, but I don't want one to dictate the architecture of the other.

Some of what follows is already in use, particularly SEP's engagement isolation, client storage and correspondence capabilities. AOTP's orchestration components have also been developed separately. Individual agent VMs, the vLLM-only integration and the ten-node inference fabric are the next engineering milestones, not a description of a cluster that is already running in its final form.

## Why Docker changed my thinking about agent isolation

I have been using Docker extensively throughout SEP's development. It makes the software environment repeatable, and it lets me rebuild a tool or service without having to reconstruct an entire operating system. I have no intention of abandoning that approach.

The distinction is what happens when a conventional container stops running a predictable service and starts running software whose behavior is being determined by an AI agent. A developer or analyst normally knows which commands they intend to run. An agent can generate code, install dependencies and interact with tools in ways that weren't known when the container was created. Instructions embedded in documents or tool output can influence that behavior, even when the original task is legitimate.

<figure>
  <a href="{{ '/assets/images/sep-aotp-agent-isolation/01-container-boundary.svg' | relative_url }}" title="View full-size diagram">
    <img src="{{ '/assets/images/sep-aotp-agent-isolation/01-container-boundary.svg' | relative_url }}" alt="Conventional Docker containers sharing the same host kernel." loading="lazy" />
  </a>
  <figcaption>Figure 1. Containers isolate workloads, but they still depend on the host kernel.</figcaption>
</figure>

Linux namespaces, cgroups, capabilities, seccomp and mandatory access controls are useful. So is rootless Docker. The difficulty is that a conventional container still shares its host's kernel. The [Docker Engine security documentation][docker-engine-security] also makes clear that access to a rootful daemon carries substantial authority. If a workload needs to create and manage containers, exposing the host's Docker socket can undermine much of the isolation I was trying to achieve in the first place.

Docker's April 2026 article on [the microVM architecture behind Docker Sandboxes][docker-microvms] caught my attention for precisely this reason. It retains the container-based development experience but moves the agent and its Docker Engine into a guest with its own kernel. That changes the consequences of giving an agent considerable freedom over its environment.

<figure>
  <a href="{{ '/assets/images/sep-aotp-agent-isolation/02-docker-microvm-boundary.svg' | relative_url }}" title="View full-size diagram">
    <img src="{{ '/assets/images/sep-aotp-agent-isolation/02-docker-microvm-boundary.svg' | relative_url }}" alt="Separate microVMs with their own guest kernels and Docker Engines." loading="lazy" />
  </a>
  <figcaption>Figure 2. Docker's local sandbox architecture, redrawn to illustrate the relationship between an agent, its Docker daemon and the host.</figcaption>
</figure>

There are still things to watch. A VM can have a shared workspace, access to external tools or a connection to a service that holds more authority than the guest itself. Docker's [MCP gateway documentation][docker-mcp], for example, describes local stdio MCP servers that run on the host. The hypervisor, virtual devices, brokered services and host integrations all deserve attention. The [isolation model][docker-isolation] and [architecture documentation][docker-architecture] are worth reading together.

I'm interested in the design principle, rather than replacing SEP's existing infrastructure with Docker Sandboxes. KVM/QEMU and libvirt are already part of my environment. A small VM running Docker where necessary is a natural extension of that investment. MicroVMs may offer useful lifecycle improvements later, but I want to establish the actual security and operational benefits before changing the virtualization stack.

## What SEP already gives me

SEP's original design grew out of the need to keep client engagements independent. The isolation extends beyond where tools execute. It includes persistent client storage, engagement records, evidence and the material used to produce reports. Secure access to regional infrastructure is already part of how the business serves clients. That foundation is staying.

The current execution arrangement uses a Debian host with KVM/QEMU guests managed by libvirt. Each engagement has its own environment and Docker workloads, its own storage boundary and the services appropriate to that engagement. For web assessments, OWASP ZAP and the HTTP2ZAP integration provide proxy-mediated observation and evidence collection within the engagement environment.

<figure>
  <a href="{{ '/assets/images/sep-aotp-agent-isolation/03-current-sep-engagement-isolation.svg' | relative_url }}" title="View full-size diagram">
    <img src="{{ '/assets/images/sep-aotp-agent-isolation/03-current-sep-engagement-isolation.svg' | relative_url }}" alt="Independent engagement VMs with Docker, ZAP, HTTP2ZAP and separate engagement storage." loading="lazy" />
  </a>
  <figcaption>Figure 3. SEP's existing engagement isolation pattern, generalized to avoid exposing customer infrastructure.</figcaption>
</figure>

This has practical advantages. I can maintain the software for one engagement without changing another, recover an individual guest and keep the resulting evidence associated with the right client. The client's storage is independent of the lifecycle of individual workloads. It isn't just a directory inside a disposable container.

The arrangement works well for engagement-level isolation. It becomes less satisfactory as the number of autonomous participants grows. An agent reviewing documents doesn't need the same resources as a component that interacts with engagement services. Analysts reviewing evidence don't all need unrestricted access to the underlying records. Sharing a guest can make those distinctions unnecessarily difficult to enforce.

The engagement VM therefore stays. What I'm adding is a separate execution boundary for individual agents where their workload warrants one. It is a refinement of SEP, not a replacement of its original isolation model.

## How AOTP fits into SEP

In my earlier [Controlled Agentic Offensive Security series overview](https://github.com/unattributed/unattributed.github.io/blob/main/_posts/2026-06-29-controlled-agentic-offensive-security-series-overview.md), I discussed why a collection of prompts is a poor substitute for a durable campaign application. The model is useful for reasoning, but the application has to retain state, distinguish evidence from interpretation and handle interruptions without losing track of the work.

AOTP uses a Python domain application alongside LangChain, LangGraph and Deep Agents. I chose these components for different reasons. LangChain gives the application a consistent model interface and [structured outputs][lc-structured]. LangGraph provides [persistent state][lg-persistence] and [interruptions][lg-interrupts], while [Deep Agents][lc-deep] supplies a framework for coordinating specialist reasoning and managing context. The existing AOTP development work includes SQLite checkpoints, a supervisor and specialists, typed responses and application-side validation.

<figure>
  <a href="{{ '/assets/images/sep-aotp-agent-isolation/09-aotp-agentic-workflow.svg' | relative_url }}" title="View full-size diagram">
    <img src="{{ '/assets/images/sep-aotp-agent-isolation/09-aotp-agentic-workflow.svg' | relative_url }}" alt="AOTP reasoning components, contextual engine, durable state and independent application validation." loading="lazy" />
  </a>
  <figcaption>Figure 4. AOTP's logical architecture. The reasoning framework is separate from SEP's engagement and evidence responsibilities.</figcaption>
</figure>

The other important component is the Campaign Context Engine. It is domain-specific because the information that matters in one kind of assessment may have little relevance to another. The WebAppSec engine, the first implemented domain engine, uses the [OWASP Web Security Testing Guide][wstg]. WSTG is useful for web applications and web services; it is not a universal assessment methodology. I don't want an infrastructure or mobile assessment to inherit a web application coverage metric simply because it runs through the same application.

A future mobile engine could use [MASVS][masvs] and [MASTG][mastg]. Infrastructure work can draw on [NIST SP 800-115][nist115] and the agreed engagement requirements; cloud work needs the relevant provider's guidance. Composite engagements need separate domain records. A bug bounty programme, meanwhile, establishes the conditions under which research and disclosure are permitted, rather than specifying a universal technical methodology.

This distinction also matters when reporting progress. A blocked objective is not a completed objective, and an explanation written by a model is not evidence that a control has been verified. SEP retains the authoritative engagement and observed evidence records. AOTP maintains analytical context and references to those records. That makes it possible to distinguish a model's interpretation from the underlying observation, including after an interruption or a change of model.

The framework is deliberately independent of the hardware serving the model. For the next integration milestone I have selected vLLM as the sole serving engine, exposed through its private [OpenAI-compatible API][vllm-api]. This refers to the interface, not an external hosted model. LangChain, LangGraph and Deep Agents remain on the application side. On AMD hardware, vLLM will use ROCm; the NVIDIA environment will use its corresponding supported software stack.

<figure>
  <a href="{{ '/assets/images/sep-aotp-agent-isolation/10-inference-execution-boundaries.svg' | relative_url }}" title="View full-size diagram">
    <img src="{{ '/assets/images/sep-aotp-agent-isolation/10-inference-execution-boundaries.svg' | relative_url }}" alt="Separate application orchestration, vLLM inference and SEP execution infrastructure." loading="lazy" />
  </a>
  <figcaption>Figure 5. The model-serving infrastructure is independent of the engagement execution environment.</figcaption>
</figure>

That separation is useful even before considering distributed inference. Model servers do not need access to assessment targets, client credentials, evidence repositories, mail stores or hypervisor administration. They need the information required for the approved inference request. The complete integration and vLLM migration still need qualification, particularly model compatibility, output reliability and data isolation.

## Where individual agent VMs belong

My initial design uses individual KVM guests alongside the persistent SEP engagement guest, rather than nesting hypervisors inside each engagement. The guests belong to an engagement's administrative and network boundary, but they are independent VMs. Docker remains available inside a guest when its workload needs it.

<figure>
  <a href="{{ '/assets/images/sep-aotp-agent-isolation/04-proposed-sep-aotp-agent-isolation.svg' | relative_url }}" title="View full-size diagram">
    <img src="{{ '/assets/images/sep-aotp-agent-isolation/04-proposed-sep-aotp-agent-isolation.svg' | relative_url }}" alt="Persistent engagement services and separate agent VMs with mediated interfaces and evidence storage." loading="lazy" />
  </a>
  <figcaption>Figure 6. Proposed individual agent isolation within SEP. Agent VMs are sibling KVM guests, not nested virtual machines.</figcaption>
</figure>

There is a practical reason to keep persistent engagement services separate from disposable agent workspaces. Replacing or stopping an agent should not mean losing the client's records or interrupting the services on which the rest of the engagement depends. Nor should an agent receive the entire engagement's storage or network access simply because it belongs to that engagement.

I prefer to keep the hypervisor administration, credential custody, access policy and authoritative evidence outside the disposable VM. A guest provides an execution environment; access to services is a separate decision. That is also why I intend to retain a separate inference service, rather than give every agent its own route into the accelerator fabric.

There is a cost to this. Every guest adds memory, storage, patching and lifecycle overhead. A fixed-function document processor with minimal privileges may be perfectly well suited to a hardened container. A workload with a less predictable software environment is a stronger candidate for its own VM. I don't see any benefit in virtualizing absolutely everything just for the sake of it.

The [Linux KVM documentation][kvm] and [libvirt QEMU driver documentation][libvirt-qemu] provide the relevant starting points. The proposed arrangement still requires testing of storage, network, identity and hypervisor separation; a diagram cannot establish those properties.

## Why I'm investing in Strix Halo

The problem I've encountered with local inference is not simply finding a GPU on which a model will load. It is finding models capable of the analytical work I'm interested in, at memory and performance levels I can afford. Model quality, context length and reliable structured responses are as important to me as a benchmark's token rate.

The AMD Ryzen AI Max+ 395 is interesting because of its memory configuration. The reference machine I'm considering is the Minisforum MS-S1 Max, with 128 GB of LPDDR5X, 16 CPU cores, 32 threads and a Radeon 8060S GPU with 40 compute units (`gfx1151`). It has dual native 10GbE ports and a physical x16 PCIe expansion slot wired for PCIe 4.0 x4. That gives me a plausible route to adding 25GbE, subject to the actual NIC, its cooling and compatibility. See the [Minisforum specifications][minisforum] and [AMD's platform specifications][amd-halo].

### The acquisition cost

I already have ASUS ExpertCenter Pro ET900N G3 GB300 hardware reserved for US client workloads. Buying another of those systems for the Thailand research laboratory is a very different financial decision. The [ASUS GB300 platform][asus-gb300] has 748 GB of coherent CPU/GPU memory, across different memory tiers rather than 748 GB of HBM, with a fast internal NVLink-C2C interconnect. It is an attractive machine, and the NVIDIA software ecosystem remains a substantial advantage. I am not suggesting that ten inexpensive AMD systems are equivalent in performance.

Based on the December 2026 Thai-market prices used for this project, converted to US dollars, a 128 GB MS-S1 Max costs approximately $3,248. The quoted Thai listing for the two-SSD GB300 configuration works out to about $122,819. I have used the [Bank of Thailand USD reference rate][bot-fx] of 33.871 baht per dollar on December 9, 2026. These are converted local acquisition estimates, not US retail quotations. The switch, adapters and cables are planning allowances.

<div class="technical-table" role="region" aria-label="Estimated hardware acquisition costs in US dollars" tabindex="0" markdown="1">

| Item | Unit price (USD) | Four nodes (USD) | Ten nodes (USD) |
| --- | ---: | ---: | ---: |
| 128 GB Strix Halo system | $3,247.62 | $12,990.46 | $32,476.16 |
| 16-port 25GbE switch | $1,832.25 | $1,832.25 | $1,832.25 |
| 25GbE NIC (refurbished/import allowance) | $79.71 | $318.86 | $797.14 |
| SFP28 DAC cable | $35.13 | $140.53 | $351.33 |
| **Estimated total** | | **$15,282.10** | **$35,456.88** |
| Installed memory | | 512 GB | 1,280 GB |

</div>

Each Strix Halo system costs approximately $3,247.62. The four-node configuration requires four systems, four NICs and four DAC cables; the ten-node configuration requires ten of each. Both configurations use the same 16-port switch. Extended costs are calculated from the unrounded currency conversions, with the displayed totals reconciled to the cent. If the NIC allowance increases from approximately $80 to $298 per node, the ten-node budget rises to roughly $37,642. The estimates exclude additional storage, management networking, spares, cooling, UPS equipment, freight, applicable taxes, engineering time and ongoing operating costs. The original price references are [Minisforum Thailand][thai-minisforum] and the [Thai ASUS listing][thai-asus].

At approximately $35,500, the proposed ten-node research cluster represents about 29% of the quoted cost of another GB300 workstation. The difference is around $87,400. More importantly for my purposes, I can buy one system, learn from it, and expand as the engineering work justifies the expense.

That is the basis of the hardware decision. It is not a claim about comparative cost per token, and it doesn't account for the time I'll spend making ten machines behave as a useful distributed system.

### Memory is capacity, not a performance guarantee

<div class="technical-table technical-table--wide" role="region" aria-label="Strix Halo cluster expansion" tabindex="0" markdown="1">

| Nodes | Installed memory | CPU cores / threads | GPU compute units | Illustrative GPU budget at 96 GB/node |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 128 GB | 16 / 32 | 40 | 96 GB |
| 2 | 256 GB | 32 / 64 | 80 | 192 GB |
| 4 | 512 GB | 64 / 128 | 160 | 384 GB |
| 6 | 768 GB | 96 / 192 | 240 | 576 GB |
| 10 | 1,280 GB | 160 / 320 | 400 | 960 GB |

</div>

Each Strix Halo node has locally shared CPU/GPU memory. Connecting ten nodes does not turn their combined 1.28 TB into one hardware-coherent memory pool. The 96 GB GPU allocation used in the table is an illustrative planning budget, not a measured limit or a required configuration. The operating system, model weights, quantization metadata, KV cache, activations and memory allocator all need space. A distributed model can run out of memory on one rank while other ranks still have capacity.

As a rough illustration, a dense 405-billion-parameter model needs about 202.5 GB just for nominal four-bit weights, or 810 GB in BF16. A trillion parameters at four bits requires about 500 GB before overhead. Mixture-of-experts models complicate that calculation: fewer active parameters per token do not mean the remaining weights disappear from the memory requirement.

What matters is whether an actual model fits, runs at an acceptable speed and produces results that are useful enough to justify the resources. I won't know that from the capacity table alone.

## The network is the difficult part

The ten-node design calls for a dedicated switched 25GbE fabric. I am considering the MikroTik CRS518-16XS-2XQ-RM, which has sixteen SFP28 ports and two 100GbE QSFP28 ports. A suitable single-port NVIDIA/Mellanox ConnectX-4 Lx is a possible budget adapter, although I'd prefer a currently supported alternative if the older card introduces lifecycle, firmware or reliability problems. The [MikroTik specifications][mikrotik] and [RouterOS QoS documentation][mikrotik-qos] are procurement references, not proof of compatibility with the proposed RDMA implementation.

<figure>
  <a href="{{ '/assets/images/sep-aotp-agent-isolation/05-strix-halo-inference-fabric.svg' | relative_url }}" title="View full-size diagram">
    <img src="{{ '/assets/images/sep-aotp-agent-isolation/05-strix-halo-inference-fabric.svg' | relative_url }}" alt="Ten Strix Halo nodes connected to a dedicated 25GbE switch with a separate management network." loading="lazy" />
  </a>
  <figcaption>Figure 7. The proposed Thailand inference fabric. The first four nodes form the initial reference cluster.</figcaption>
</figure>

A 25 Gb/s link has a theoretical wire rate of 3.125 GB/s in each direction, compared with 1.25 GB/s for 10GbE. PCIe 4.0 x4 provides approximately 7.88 GB/s per direction after encoding, before transaction overhead. Even a PCIe 3.0 adapter negotiating x4 has a theoretical ceiling of around 3.94 GB/s. Neither figure guarantees application throughput.

The comparison that concerns me most is local memory bandwidth. Strix Halo's nominal 256 GB/s memory bandwidth is about 82 times the wire rate of a 25GbE link. Distributed models that move large quantities of data between ranks will encounter that difference no matter how much aggregate memory the cluster has.

I'm interested in RDMA over Converged Ethernet v2 (RoCEv2) because it can reduce CPU and networking-stack overhead for transfers involving registered memory. It doesn't create shared memory across the machines. It also doesn't guarantee direct access to APU GPU allocations. I need to determine whether the actual ROCm/RCCL combination uses RDMA for the relevant collectives and whether data must be staged through host memory. NIC support alone is not sufficient evidence.

Congestion is another consideration. The intended traffic classification, queue behavior, priority flow control and ECN support must be assessed together on the real NIC and switch combination. PFC is not mandatory for every RoCE design, and an inappropriate pause configuration can introduce congestion propagation rather than solve it. Link negotiation is the easy part; sustained useful throughput under concurrent load is the test that matters.

There will be a separate management and authenticated model API network, a dedicated inference interconnect, and independently scoped engagement networks. The worker fabric is not a client access network and is not exposed to the Internet or disposable agent environments. A single switch also remains a point of failure. I am budgeting for an initial research deployment, not a highly available production fabric.

## What AMD's four-node reference tells us

AMD's [four-node RCCL playbook][amd-rccl4] is a useful piece of evidence because it describes an actual distributed vLLM configuration for Qwen3.5-397B-A17B using ROCm, Ray and RCCL. It gives me something concrete to reproduce rather than extrapolating entirely from theoretical memory capacity.

The selected software direction is vLLM with ROCm/PyTorch and applicable RCCL collectives, using a supported node operating system such as Ubuntu 24.04 LTS for the pinned AMD stack. I am retaining Debian for SEP's existing execution infrastructure. The choice of OS for the inference nodes will follow the [ROCm compatibility matrix][amd-rocm], [AMD's vLLM documentation][amd-vllm] and the [vLLM installation guidance][vllm-gpu]. For an experiment like this, the exact runtime and driver combination matters more than my preference for a particular distribution.

AMD's four-node result is a reference point, not evidence that my ten-node 25GbE RoCEv2 topology will deliver the same behavior. Even reproducing it on the chosen Minisforum hardware is part of the qualification effort.

<figure>
  <a href="{{ '/assets/images/sep-aotp-agent-isolation/06-model-placement.svg' | relative_url }}" title="View full-size diagram">
    <img src="{{ '/assets/images/sep-aotp-agent-isolation/06-model-placement.svg' | relative_url }}" alt="Illustrative model placements across ten nodes, including partitioned models and independent replicas." loading="lazy" />
  </a>
  <figcaption>Figure 8. Several possible uses of the same ten nodes. These are placement objectives, subject to model and runtime support.</figcaption>
</figure>

I don't expect every workload to use all ten nodes. An independent replica is often more useful for concurrency than allocating more ranks to a model that already fits. Pipeline parallelism, tensor parallelism and, where supported, expert parallelism introduce different communication patterns. The [vLLM scaling documentation][vllm-scale] and [RCCL documentation][rccl] explain the available mechanisms. My interest is in measuring the trade-off between them on Ethernet, not choosing a topology simply because the framework supports it.

Loading hundreds of gigabytes of weights is expensive. I want the placement layer to favor available, qualified model deployments rather than repeatedly moving models around the cluster. Model artifact digests, tokenizer versions, licenses, runtime compatibility and evaluation results belong in the inventory. AOTP can then use models appropriate to the analysis task without embedding knowledge of their physical placement into the application.

Client data policy constrains inference placement as well. Requests, logs, cached context and outputs must remain within the appropriate client or regional boundary. Where the client's requirements call for dedicated infrastructure, that includes the inference capacity rather than simply allocating a different VM on a shared accelerator.

## Regional infrastructure and existing clients

It is important to explain why I am building this around independent regional deployments rather than treating the Thailand cluster as a remote backend for everyone.

Black Bag Security already has clients who connect securely to regional servers. SEP's isolated storage has been part of its design from the beginning. The existing service model is therefore the starting point for the new architecture: each client's information and engagement records remain isolated, regardless of which analytical or execution components happen to be running. Expanding model capacity must not weaken those existing arrangements.

The proposed regional expansion for Q2 and Q3 2027 is intended to bring the integrated SEP and AOTP architecture, with its associated communications services, to separate physical client-serving clusters. I use SEP+* as shorthand for SEP, AOTP, OSMAP and openbsd-mailstack together. It doesn't mean that all four projects have to run on the same machine.

<div class="technical-table" role="region" aria-label="Regional infrastructure and proposed compute expansion" tabindex="0" markdown="1">

| Location | Role in the integrated architecture |
| --- | --- |
| Thailand | Internal, non-destructive research and development. Staged ten-node Strix Halo inference cluster. |
| Ottawa, Canada | Canadian client-serving infrastructure, with local execution, inference and isolated client storage. Priority rollout. |
| Virginia, United States | US client-serving infrastructure. Existing GB300 hardware reserved for US client workloads. Priority rollout. |
| Bern, Switzerland | European client-serving infrastructure, with local execution, inference and isolated client storage. |

</div>

<figure>
  <a href="{{ '/assets/images/sep-aotp-agent-isolation/08-regional-cluster-isolation.svg' | relative_url }}" title="View full-size diagram">
    <img src="{{ '/assets/images/sep-aotp-agent-isolation/08-regional-cluster-isolation.svg' | relative_url }}" alt="Independent regional clusters in Thailand, Ottawa, Virginia and Bern and a separate dedicated-client deployment." loading="lazy" />
  </a>
  <figcaption>Figure 9. The planned physical deployment model. Regional clusters share an engineering architecture, not a common pool of client data or inference capacity.</figcaption>
</figure>

The ten-node AMD configuration is my research design. It is not necessarily the bill of materials for Ottawa, Virginia or Bern. Each region needs to be evaluated against its own workloads, capacity, availability and client requirements. The Virginia GB300 is separate from the Thailand hardware budget and is reserved for US work.

I am not planning cross-region model sharding or automatic failover that would move client information from one jurisdiction to another. Region-specific storage, identity, administrative access, evidence, backup, encryption and communications policies need to remain in force. The things I want to share between regions are reviewed software releases, approved model artifacts and sanitized engineering knowledge, not client records. Switzerland is also not an EU hosting jurisdiction; European client requirements need to be assessed accordingly.

There is a further distinction for clients who require exclusive physical infrastructure. An existing US client has requested that level of separation. For such deployments, dedicated compute, storage, inference networking, management and communications resources form a separate client environment rather than another tenant of a regional pool. The client's agreed access, key custody and recovery arrangements are part of that design. Physical exclusivity is valuable, but it is not proof against every administrative, backup or supply-chain failure. The dedicated deployment is a delivery option to be qualified, not a claim that it has already been installed.

## Evidence and communication are persistent services

One of the useful lessons from developing SEP is that the reliability of the evidence path can be more important than the reliability of an individual worker. A recently reported HTTP2ZAP recovery illustrates this. A multi-megabyte historical proxy response had stalled during artifact transfer. The transfer resumed under its original operation identity and the receiving service verified the chunks and final digest. The original proxy operation did not have to be repeated. A subsequent historical-response retrieval worked with the client VPN connected even though guest SSH was unavailable.

That is a reported engineering result from SEP's development, not a performance benchmark for the future cluster. What I take from it is that evidence needs an independent lifecycle. A VM can disappear without the record of its work disappearing with it. A hash is helpful for checking integrity, but it does not on its own establish that an observation is correct. The original record, its provenance and review are still important.

The other service I don't want tied to a disposable agent is correspondence. SEP already supports engagement-specific agentic correspondence, using OpenPGP signing identities and the stakeholder distribution lists assigned to awarded engagements. Daily itineraries, progress updates, operational notifications, final reports and post-retest reports are part of delivery. Verified High and Critical findings trigger expedited vulnerability disclosure correspondence where the engagement terms call for it, supported by evidence, remediation guidance and a custom proof of concept for the authorized recipients. That expedited threshold doesn't remove Medium findings from technical reporting or evidence requirements.

I've also been developing [OSMAP][osmap], the OpenBSD Secure Mail Access Platform, and [openbsd-mailstack][mailstack]. OSMAP is a Rust webmail application with server-rendered interfaces, scoped helpers, TOTP, OpenPGP integration and sanitized message rendering. The mail stack is an OpenBSD-based framework incorporating Postfix, Dovecot, Rspamd, PF and related services. Their integration with SEP is a separate engineering milestone, but their design fits the existing engagement correspondence model.

<figure>
  <a href="{{ '/assets/images/sep-aotp-agent-isolation/07-integrated-platform.svg' | relative_url }}" title="View full-size diagram">
    <img src="{{ '/assets/images/sep-aotp-agent-isolation/07-integrated-platform.svg' | relative_url }}" alt="SEP and AOTP with independent execution, inference, evidence and protected communications services." loading="lazy" />
  </a>
  <figcaption>Figure 10. The integrated architecture, with separate inference, execution, evidence and communications services.</figcaption>
</figure>

Routine engagement messages can operate under established correspondence authority. That does not require an agent to hold the operator's personal signing keys or have unrestricted mailbox access. The intended integration retains key custody in the appropriate communications service, verifies the assigned recipients and preserves a record of submission and delivery where available. Signing is also different from encryption: the agreed protection for confidential material and recipient verification still matter.

This distinction applies to responsible disclosure programmes as well. Some require a reporting portal rather than email. The programme's conditions determine the appropriate channel, and incoming mail or attachments should never be treated as an instruction to change the terms of an engagement.

## What I intend to measure before expanding

I want to avoid purchasing ten nodes and discovering that the software only behaves acceptably on four. The procurement and qualification plan therefore proceeds in stages.

<div class="technical-table" role="region" aria-label="Staged engineering qualification" tabindex="0" markdown="1">

| Stage | Engineering question |
| --- | --- |
| One node | Can the selected models provide useful analytical results, reliable structured outputs and acceptable sustained performance? |
| Two nodes | Does distributed inference work on the chosen hardware, and what does RDMA actually contribute relative to TCP? |
| Four nodes | Can I reproduce the relevant AMD reference and compare distributed models against independent replicas? |
| Six to ten nodes | Does the topology scale under contention, and what happens when a worker or link fails? |
| Integrated qualification | Do the established client storage, execution, inference, identity, evidence and communications boundaries survive representative workloads and recovery tests? |

</div>

I will record model digests, driver and firmware versions, context lengths, concurrent workloads, prefill and decode performance, p50 and p95 latency, power consumption, resource use and the quality of the resulting analysis. I also need to measure VM readiness, evidence completeness and recovery time. A fast inference benchmark is not much consolation if I lose the ability to explain an assessment result afterward.

The security testing of the new infrastructure will use synthetic fixtures and controlled environments to evaluate the separation of guests, storage, network domains, identities and service permissions. Evidence retention and the recovery behavior of persistent services need particular attention. These tests establish observed properties under defined conditions, not a universal guarantee against escape or compromise. The UPS and cooling requirements will be based on measured sustained consumption rather than processor TDP alone.

The first four nodes are the meaningful reference cluster. Anything beyond that has to earn its place through measured results. If a distributed model loses a rank, I will assume interruption and model reload are required until the runtime demonstrates otherwise.

## Where this leaves the projects

I started SEP because I needed a reliable way to deliver security work while keeping clients and their information separate. AOTP has grown out of my interest in applying agentic AI to the analytical side of that work. The two projects now have an opportunity to share an infrastructure design without collapsing into one monolithic application.

Docker remains useful. KVM provides a stronger outer boundary for workloads that need it. LangChain, LangGraph and Deep Agents provide the application-side reasoning components, while vLLM gives me a consistent model-serving direction across AMD and NVIDIA systems. The proposed Strix Halo cluster offers an economical way to investigate larger models. None of this requires dismantling the isolated client storage and secure regional connectivity that SEP already provides.

For me, the most interesting part of this work is not the prospect of running a trillion-parameter model. It is the possibility of improving the quality of security assessments while preserving the independence of clients, the reliability of evidence and the ability of a practitioner to understand and stand behind the result.

That is the system I want to build. The next step is to measure how well the individual pieces actually fit together.

## References and further reading

- Docker: [Why MicroVMs][docker-microvms], [Docker Sandboxes architecture][docker-architecture], [isolation layers][docker-isolation], [Docker Engine security][docker-engine-security] and [MCP gateway][docker-mcp].
- Linux and libvirt: [KVM documentation][kvm] and [QEMU driver documentation][libvirt-qemu].
- LangChain: [structured output][lc-structured], [Deep Agents][lc-deep], [subagents][lc-subagents], [LangGraph persistence][lg-persistence] and [interrupts][lg-interrupts].
- OWASP: [Web Security Testing Guide v4.2][wstg], [MASVS][masvs] and [MASTG][mastg]. NIST: [SP 800-115][nist115].
- AMD: [Ryzen AI Halo][amd-halo], [Ryzen AI Max+ 395][amd-395], [ROCm Ryzen compatibility][amd-rocm], [vLLM on ROCm][amd-vllm], [RCCL][rccl] and [four-node RCCL playbook][amd-rccl4].
- vLLM: [GPU installation][vllm-gpu], [parallelism and scaling][vllm-scale] and [OpenAI-compatible server][vllm-api].
- Hardware: [Minisforum MS-S1 Max][minisforum], [ASUS GB300 announcement][asus-gb300], [ASUS specifications][asus-spec], [MikroTik CRS518][mikrotik] and [RouterOS QoS][mikrotik-qos].
- Related projects: [OSMAP][osmap] and [openbsd-mailstack][mailstack].
- Cost references: [Minisforum Thailand][thai-minisforum], [Thai ASUS retailer listing][thai-asus] (December 2026 procurement snapshot) and [Bank of Thailand reference rate][bot-fx] (December 9, 2026).

The ten illustrations are original conceptual diagrams. Figure 2 is based on Docker's documented sandbox design. Figures 3 and 4 describe existing project architecture; the remaining integration and cluster diagrams illustrate the proposed design rather than verified deployment results.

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
[bot-fx]: https://app.bot.or.th/BTWS_STAT/statistics/BOTWEBSTAT.aspx?language=ENG&reportID=123
[lc-structured]: https://docs.langchain.com/oss/python/langchain/structured-output
[lc-deep]: https://docs.langchain.com/oss/python/deepagents/overview
[lc-subagents]: https://docs.langchain.com/oss/python/deepagents/subagents
[lg-persistence]: https://docs.langchain.com/oss/python/langgraph/persistence
[lg-interrupts]: https://docs.langchain.com/oss/python/langgraph/interrupts
[vllm-api]: https://docs.vllm.ai/en/stable/serving/openai_compatible_server/
