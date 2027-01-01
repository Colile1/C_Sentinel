# .devcontainer

Runs the whole system in [GitHub Codespaces](https://codespaces.new/Colile1/C_Sentinel), so it can be tried without
installing anything.

| File | Purpose |
|---|---|
| `devcontainer.json` | The machine, its ports, and what runs when it is created, started and opened |
| `wait-for-docker.sh` | Waits until Docker is ready, before setup and before each start |
| `start.sh` | Starts the stack, then the console |

- The first start installs packages and builds the images, which takes several minutes.
- The console opens by itself. If it does not, open port 8010 in the **Ports** tab.
- The terminal prints the logins. They are random and belong to this codespace only.
- **Keep every port private.** This console can run scripts and stop containers.
- The Neo4j Browser page opens but cannot sign in here. Use the console's Knowledge graph screen.
- Stop or delete the codespace afterwards at <https://github.com/codespaces>, because it uses your free hours.

`.github/workflows/codespace.yml` builds this container and checks that every part answers.
