# Proposal: Generate a Software Version Description from an FPGA release package

**Status:** Proposal for review; no SVD generator is implemented by this document.

## Purpose

Add an SVD generation workflow for a released FPGA product modeled by HDL Architect. The Software Version Description (SVD) would identify the exact product release and document its contents, changes, adaptation data, installation information, and known issues.

The generator should use the release package as evidence of what was delivered. It should reuse SDD information where useful, while leaving release-specific judgments and narrative reviewable by the project team.

The initial DID target is DI-IPSC-81442A, subject to the DID revision and tailoring required by the applicable contract. The public Protogate Freeway SVD is a useful example of document organization and of referencing companion documents for installation instructions.

## Proposed responsibility split

1. The design repository contains project and document settings, the SDD, and any scaffolded SVD sections requiring project input.
2. CI/CD builds a release staging directory from the modeled design, FuseSoC cores, build outputs, and selected companion documents.
3. CI/CD packages that directory as a versioned `.tar.gz` archive and records its release metadata.
4. `ha gen svd` reads the package and metadata, reuses appropriate SDD facts, and generates the SVD document and a file inventory.
5. A human reviews the generated SVD and completes or approves the release-specific narrative sections.

The generator does not decide which design changes are significant, claim that a release has no known issues, or infer that unshipped documents are irrelevant.

## Candidate release package layout

```text
drone-control-fpga-1.2.0/
├── release.yaml
├── README.md
├── binary/
│   └── fpga_binary
├── cdrls/
│   ├── sdd/
│   ├── test/
│   └── ...
└── src/
    ├── design/
    └── vendorip/
```

CI/CD archives the directory as `drone-control-fpga-1.2.0.tar.gz`. The directory names are conventions for classifying package contents, not a replacement for metadata. The exact required files and subdirectory names remain to be agreed.

`release.yaml` is a candidate for release facts that cannot be inferred safely from filenames, such as product identity, version, release date, intended recipient or variant, and any build/configuration identifier needed to distinguish the delivered product. Whether this file is inside the archive or provided beside it is an open question.

The archive is the authoritative record of packaged files. The SVD generator can enumerate archive members and compute file hashes. CI/CD can publish an archive checksum as a sidecar so the SVD does not need to contain a checksum of an archive that itself contains the SVD.

## SVD section mapping

| SVD section | Proposed source and handling |
|---|---|
| 1.1 Identification | Release metadata plus project/model identity. Scaffold recipient and identifiers when not available from metadata. |
| 1.2 System overview | Reuse SDD overview and context where appropriate; scaffold release-specific history, organizations, and operating-site details for review. |
| 1.3 Document overview | Generated standard purpose and organization text; allow project-specific security/privacy text when needed. |
| 2 Referenced documents | Seed from SDD references and package documents; review document identifiers, revisions, dates, and sources. |
| 3.1 Inventory of materials released | Generate the archive identity and summarize its included release materials and documentation. |
| 3.2 Inventory of software contents | Generate a file-level inventory from the exact archive, using package paths to identify software files. Include paths and, if useful, size and digest. |
| 3.3 Changes installed | Scaffold for release-specific changes and their effects. Git/model differences can provide agent-generated suggestions, but change-record associations and impact statements require review. |
| 3.4 Adaptation data | Scaffold for site-unique data and changes. Do not report “not applicable” without an explicit project decision. |
| 3.5 Related documents | Generate candidates by comparing SDD/release references with documents in the package; human or agent confirms which pertinent documents are not included. |
| 3.6 Installation instructions | Scaffold or reference an installation/programming guide. Confirm release-specific prerequisites, verification steps, precautions, and point of contact. |
| 3.7 Possible problems and known errors | Scaffold for release-specific known issues and handling instructions. Require explicit review, including an affirmative no-known-issues statement when applicable. |
| 4 Notes | Generate acronym candidates from the assembled document; review definitions and any additional glossary/background material. |

This mapping is a proposal, not a claim that package structure alone supplies all DID-required content. Contract tailoring and the actual release process determine the final requirements.

## Configuration and interface

The existing SDD configuration is stored in the design repository. It could be extended with SVD document settings, or a dedicated SVD configuration could be added. YAML versus TOML is not a requirement of this proposal.

Keep reusable project/document settings in the design repository. Keep release-specific facts with the corresponding release package or its CI-produced metadata so a later release does not overwrite the information needed to reproduce an earlier SVD.

The CLI shape is open. Possible inputs include an archive and a design configuration, for example:

```text
ha gen svd --package release/drone-control-fpga-1.2.0.tar.gz
```

The output location could follow the SDD convention under `gen/doc/svd/` and include Markdown plus Word output if the SDD's document-generation approach is reused.

## Important packaging question: including the SVD

If `cdrls/svd/` is inside the archive that the SVD describes, there is a generation-order dependency: the SVD must be generated before the final archive, but the final archive is the input whose exact contents the SVD is meant to inventory. An archive checksum cannot be embedded in that same archive's SVD without a self-reference problem.

Possible approaches to resolve this:

1. Deliver the SVD beside the archive, not inside it. The SVD describes and identifies the archive; CI publishes both together.
2. Generate from a staging directory or pre-SVD package manifest, insert the SVD, then create the final archive. The SVD can identify the archive by name/version, while CI publishes the final checksum externally.
3. Put the SVD in the archive but explicitly exclude it from the software-file inventory and avoid recording a self-referential archive digest.

The preferred approach should be chosen before fixing the package contract.

## Open decisions

- Which exact release files and directory names are required, and which are optional?
- Is source always included, or does package composition depend on the intended recipient?
- Which build outputs are required for an FPGA release, and how are device/board variants identified?
- Does the package include test plans/reports and other CDRLs, or only reference them?
- Is `release.yaml` inside the archive, beside it, or produced as a CI artifact?
- Is the SVD a companion deliverable or part of the archive?
- Should the generated file inventory appear in the SVD body, an appendix, or a separately referenced manifest?
- Which release facts are required in the package descriptor versus scaffolded SVD Markdown?

## Suggested first increment

Agree on a small package contract and create one representative release package. Then implement only the package reader and generated sections 3.1 and 3.2 against that example. Add 3.5 candidate generation after document metadata and package inclusion rules are clear. Scaffold the remaining release-specific sections using the established SDD workflow.

## References

- [DI-IPSC-81442A: Software Version Description](https://quicksearch.dla.mil/qsDocDetails.aspx?ident_number=205921)
- [Protogate Freeway Software Version Description](https://protogate.com/support/manuals/DC-900-2023.SVD/DC-900-2023.pdf)
