# Spike: viewing built models in Blender through an MCP server

Product owner, 7 Dec 2026: "keep it as a spike". Blender is a **viewer only**: FreeCAD stays the source of the geometry,
the checks, STEP, flat patterns and drawings (ADR-0005, ADR-0007). Nothing here is part of the platform or CI.

## Result

The synthetic ESP arrangement (452 parts) exported from its FreeCAD model as glTF and imported into Blender 5.3 on the
Windows host: true size in metres, part names kept, sorted into one collection per subsystem through the MCP server.

## Connecting the coding assistant to Blender

The assistant runs in the Dev Container; Docker runs inside WSL (NAT networking); Blender runs on Windows.

1. **Blender add-on** (Windows): the "MCP for Blender" add-on (package `mcp-for-blender`; install or update it with
   `uvx mcp-for-blender install-addon` on Windows). In its preferences set **Bind Address** to the Windows host's
   address on the WSL network (below); `localhost` cannot be reached from WSL. Then in the 3D view: N panel →
   MCP for Blender → Connect to MCP server (the address applies on the next connection).
2. **Firewall** (Windows, admin PowerShell), port 9876 for the WSL network only:

   ```powershell
   New-NetFirewallRule -DisplayName "Blender MCP (WSL)" -Direction Inbound -Protocol TCP -LocalPort 9876 -Action Allow -RemoteAddress 172.16.0.0/12
   ```

3. **MCP server** (in the Dev Container): the assistant's global configuration `~/.copilot/mcp-config.json`, not the
   workspace's `.vscode/mcp.json` (a Windows path there would break the project for others). The server runs in the
   container with the container's `uvx`; telemetry off, so no model data leaves the machine:

   ```json
   {
     "mcpServers": {
       "blender": {
         "type": "local",
         "command": "uvx",
         "args": ["mcp-for-blender"],
         "env": { "BLENDER_HOST": "<windows host address>", "BLENDER_PORT": "9876", "DISABLE_TELEMETRY": "true" },
         "tools": ["*"]
       }
     }
   }
   ```

   A server in the Copilot CLI configuration on Windows is not used by this agent.

**The Windows host's address on the WSL network** (`host.docker.internal` does not exist here) is WSL's default
gateway, and can change after a reboot:

```bash
docker run --rm --network host --entrypoint sh iaiep-freecad-worker:dev -c "awk '\$2==\"00000000\"{print \$3}' /proc/net/route"
# little-endian hex: 01901BAC -> 172.27.144.1
```

Check: `timeout 3 bash -c "echo > /dev/tcp/<address>/9876" && echo open`. "Connection refused" means the firewall
passes but Blender does not listen on that address (bind address, server not started); a timeout means the firewall.

## Exporting and importing a model

```bash
sh spikes/blender/export_glb.sh out/esp-synthetic/arrangement/esp_synthetic.FCStd out/esp-synthetic/arrangement/esp_synthetic.glb
```

`freecadcmd` has no GUI meshes, so `Import.export` writes empty nodes unless every shape is tessellated first
(`export_glb.py`, 0.5 mm deflection). Blender reads the file from the workspace through
`\\wsl.localhost\<distro>\<workspace path on WSL>\out\...`.
The assistant then imports it with `bpy.ops.import_scene.gltf` and sorts the parts by their name prefix
(`hopper-`, `casing-`, `inlet-`, `outlet-`, `roof-`). Outputs stay in the git-ignored `out/`.

## Findings

- The MCP tool `look` fails: Blender writes its screenshot to a Windows temp path the server in the container cannot
  read. Render instead with a camera into `out/` (Workbench engine; it colours by the material's viewport colour
  `diffuse_color`, not its shader).
- Not part of the build: making it permanent would mean a glTF export in the worker (`iaiep-system --build`), an image
  rebuild and the integration tests.
