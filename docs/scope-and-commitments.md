# Scope and commitments

Why TIMES-OS exists, what `main` holds, what is taken on it, and what KanORS-EMR commits to.

## Purpose

TIMES-OS has two purposes. The first is to let the TIMES community run TIMES on open-source software today, from the
files it already has. That meets two needs: eligibility for projects that require open tools, and outreach to
newcomers, who can start with TIMES at no cost. It serves the users of TIMES and asks nothing new of them.

The second is to develop TIMES further in the open, for users who need more than the official release has. The
official TIMES is the starting point of that work, and everything it has stays in TIMES-OS.

## Openness with a purpose

TIMES-OS is released the way IEA-ETSAP releases TIMES: the source of a tested version, from a maintainer who answers
when something is wrong. TIMES users have relied on that for thirty years. TIMES-OS adds the evidence: open reference
models published with the results of TIMES in GAMS ([TIMES-OS-models](https://github.com/kanors-emr/TIMES-OS-models)),
and the check every release passes, which anyone with GAMS can run on a model of their own
([verification](verification.md)).

Keeping TIMES-OS in agreement with TIMES in GAMS is the maintainers' work. Everyone else needs no GAMS: those who run
TIMES-OS take a release, and those who build on it start from a complete TIMES in Python and Julia, free to take it
wherever their work leads.

## What `main` holds

**The official TIMES, as the floor.** `main` holds everything the official TIMES has, as released by IEA-ETSAP, today
v4.9.8, and builds the same model as TIMES in GAMS. For every feature TIMES has, TIMES in GAMS is the reference, and
ETSAP keeps authority over that formulation and its releases. Where TIMES-OS differs from it, TIMES-OS is corrected.
When ETSAP releases a new version, `main` moves to it. Thirty years of validation carry over, and for a model that
uses nothing beyond TIMES the engine is a choice.

![What main holds: everything in the official TIMES, and TIMES-OS additions on top](img/main-holds.png)

**TIMES-OS additions, on top.** `main` also takes features the official TIMES does not have. Each addition has a
documented formulation and test cases of its own, and is switched off unless a model asks for it. An addition never
changes the model built for a run that does not use it, and every release checks this on the open reference models:
with the additions switched off, as they are by default, `main` is the complete mirror of the official TIMES.
KanORS-EMR decides which additions `main` takes. An addition may be offered to IEA-ETSAP for TIMES itself, and that
is no condition for having it here.

**Where TIMES in GAMS looks wrong.** `main` follows it by default, so that the same files keep giving the same model,
and the difference is reported to the TIMES maintainers. A correction may be offered as an option.

Independent work is welcome on forks, and this code is meant to be a sound start for it. Forks, branches and other
work built on this code are their authors' own; the licence allows them and KanORS-EMR is not responsible for them. Reports of models that do not run or do not agree are
welcome, and the features real models need weigh in what is done next. How to bring a report, a model or a change:
[`CONTRIBUTING.md`](../CONTRIBUTING.md).

## Open use

Publishing the code makes TIMES-OS open source. What `main` commits to is more than that. It is open use, and it has
two parts.

**The same model.** For a model that uses no TIMES-OS addition, `main` builds the model that TIMES in GAMS builds.
Where it does not yet support a feature a model needs, it says so before anything is solved.

**No burden beyond the model.** Installing and running TIMES-OS should ask nothing of you that TIMES itself does not:
no environment to assemble by hand, no hidden use of your disk, no step that works on our machines and fails on yours.
Where a release still surprises a user in this way, that is a defect, and `main` is corrected.

Open use is a commitment about the software, not a service. It does not cover help with building or formulating a
model.

## Commitments for models submitted by 31 December 2026

**The engine.** If you submit DD and RUN files that TIMES-OS processes differently from TIMES v4.9.8, whether it
builds a different model or stops on a feature it does not yet support, KanORS-EMR will enhance TIMES-OS until it
builds the same model.

**The workbooks.** An open-source VedaTL parser turns model workbooks into DD and RUN files. Where it does not yet
handle a model out of the box, the modeller can close the gap, because it is open source, or its caretakers can. If neither works for a model needed in a funded project, KanORS-EMR will make that model run through
it.

**Confidentiality.** Submissions are treated in full confidence. A reduced sample that reproduces the issue, with
sensitive data removed, is all that is needed and is the best way to send one. How to send it: [`CONTRIBUTING.md`](../CONTRIBUTING.md).

These commitments are KanORS-EMR's alone. Beyond them, no timeline is promised, and work needed by a date is
commissioned work: write to KanORS-EMR.

## Independence

TIMES-OS is an independent project of KanORS-EMR. It is not an ETSAP project: ETSAP neither commissioned nor
funded it.
