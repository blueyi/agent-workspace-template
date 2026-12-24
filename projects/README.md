# projects/

Each subdirectory is a separate Git repository with its own GitHub repository. The workspace commits only this file; the registry is `repos.list` in the root.

| To | Run |
|---|---|
| Create a project and its private GitHub repository | `./ws new <project> [owner/repo]` |
| Attach an existing repository | `./ws add <url> [project]` |
| Fetch every project on a new machine | `./ws sync` |
