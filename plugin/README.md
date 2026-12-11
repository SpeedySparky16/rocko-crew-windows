# Rocko's team

A Claude Code plugin with two parts:

- **Rocko** (`/rocko <task>`): a lead who plans the work, assigns it to named team members, checks what comes back and reports with what is verified and what is not.
- **The team**: Pip (scout, Haiku), Dot (dispatcher, Haiku, picks each member's model and effort), Mack (engineer), Sage (architect), Ivy (designer), Tess (QA), Knox (security) and Ada (research). Cheap models gather context and choose the model; stronger ones do only the work that needs them.


## Install

At the prompt of a terminal session (`claude` in a terminal):

```
```

From a shell:

```
```


This repository is private: installing needs read access on GitHub and a git credential for github.com on the computer (an SSH key, or `gh auth login` then `gh auth setup-git`).

## Use

```
/rocko compare the top 3 project management tools for a small team
```

Rocko classifies the job, sends Pip for context, has Dot pick each member's model, shows the line-up, and reports back as "Rocko here." with sources and a one-line team summary.
