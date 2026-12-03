# CLAUDE.md — Output Management & Project Execution Rules

## 1. Token and Output Management

- Never attempt to generate excessively large responses.
- Keep responses concise, structured, and implementation-focused.
- Avoid generating unnecessary explanations or repeated content.
- Do not dump entire codebases or large files into the chat.
- Never attempt to implement an entire application in one response.
- Divide large tasks into smaller, independently executable phases.
- Prioritize working code over lengthy explanations.
- Avoid generating redundant documentation.

## 2. Incremental Development

For large development tasks:

1. Understand the project structure first.
2. Identify the relevant modules and dependencies.
3. Create an implementation plan.
4. Break the implementation into smaller tasks.
5. Complete one module at a time.
6. Test each module before proceeding.
7. Summarize completed work.
8. Identify the next implementation step.

## 3. Code Generation Rules

- Modify only the files required for the current task.
- Do not rewrite existing working code unnecessarily.
- Preserve existing architecture