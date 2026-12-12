import type { Plugin } from "@opencode-ai/plugin"

export const QualitySensorPlugin: Plugin = async ({ $, client }) => {
  return {
    "permission.evaluate": async (input, output) => {
      const cmd = String(input.command ?? input.args?.command ?? "")
      if (!/\bgit\s+commit\b/.test(cmd)) return

      // Bloqueia atalhos como --no-verify ou -n
      if (/\s(--no-verify|-n)\b/.test(cmd)) {
        output.decision = "deny"
        await client.session.prompt({
          path: { id: input.sessionID },
          body: {
            parts: [{
              type: "text",
              text: "Commit bloqueado: o uso de --no-verify / -n é proibido. Rode git commit normalmente para passar pelo sensor.",
            }],
          },
        })
        return
      }

      // Roda o script único do sensor
      const result = await $`.venv/bin/python scripts/sensor.py`.nothrow()
      if (result.exitCode !== 0) {
        output.decision = "deny"
        const details = (result.stdout.toString() + "\n" + result.stderr.toString()).trim()
        await client.session.prompt({
          path: { id: input.sessionID },
          body: {
            parts: [{
              type: "text",
              text: `O sensor reprovou o commit. Corrija os problemas abaixo antes de tentar novamente:\n\n${details}`,
            }],
          },
        })
      }
    },
  }
}
