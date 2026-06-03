import { useState } from "react";

import { POSES, type CustomPose } from "../avatar/vrmPoses";
import { useStore } from "../store/store";
import { pickFileUrl, type PickFilter } from "./pickFile";

type Patch = Record<string, unknown>;

type SettingsProps = {
  onSet: (patch: Patch) => void;
  onRefreshModels: () => void;
};

const ENDPOINT_PRESETS: { label: string; endpoint: string }[] = [
  { label: "Local mlx_lm.server (:8080)", endpoint: "http://127.0.0.1:8080/v1" },
  { label: "Local oMLX / LM Studio (:8000)", endpoint: "http://127.0.0.1:8000/v1" },
  { label: "Local Ollama (:11434)", endpoint: "http://127.0.0.1:11434/v1" },
  { label: "OpenAI", endpoint: "https://api.openai.com/v1" },
  { label: "Anthropic (OpenAI shim)", endpoint: "https://api.anthropic.com/v1" },
  { label: "OpenRouter", endpoint: "https://openrouter.ai/api/v1" },
];

const VRM_FILTERS: PickFilter[] = [{ name: "VRM model", extensions: ["vrm"] }];

type FilePathFieldProps = {
  label: string;
  hint?: React.ReactNode;
  value: string;
  placeholder?: string;
  filters: PickFilter[];
  onCommit: (url: string) => void;
};

function FilePathField({
  label,
  hint,
  value,
  placeholder,
  filters,
  onCommit,
}: FilePathFieldProps) {
  const [picking, setPicking] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function browse() {
    setError(null);
    setPicking(true);
    try {
      const url = await pickFileUrl(filters);
      if (url) onCommit(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setPicking(false);
    }
  }

  return (
    <div className="field">
      <label>{label}</label>
      <div className="path-row">
        <input
          type="text"
          key={value}
          defaultValue={value}
          placeholder={placeholder}
          onBlur={(e) => {
            if (e.target.value !== value) onCommit(e.target.value);
          }}
        />
        <button
          type="button"
          className="browse-btn"
          onClick={browse}
          disabled={picking}
        >
          {picking ? "…" : "Browse…"}
        </button>
      </div>
      {value ? (
        <button
          type="button"
          className="link-btn"
          onClick={() => onCommit("")}
        >
          clear
        </button>
      ) : null}
      {error ? (
        <span className="field-hint" style={{ color: "#d26a6a" }}>
          picker error: {error}
        </span>
      ) : null}
      {hint ? <span className="field-hint">{hint}</span> : null}
    </div>
  );
}

export function Settings({ onSet, onRefreshModels }: SettingsProps) {
  const config = useStore((s) => s.config);
  const llm = (config.llm as Record<string, unknown> | undefined) ?? {};
  const stt = (config.stt as Record<string, unknown> | undefined) ?? {};
  const tts = (config.tts as Record<string, unknown> | undefined) ?? {};
  const avatar = (config.avatar as Record<string, unknown> | undefined) ?? {};
  const modelsState = useStore((s) => s.modelsState);
  const setModelsLoading = useStore((s) => s.setModelsLoading);

  const currentEndpoint = String(llm.endpoint ?? "");
  const currentModel = String(llm.model ?? "");
  const avatarMode = String(avatar.mode ?? "stage");
  const customPoses = (avatar.custom_poses as CustomPose[] | undefined) ?? [];
  const mcpTools = useStore((s) => s.mcpTools);
  const mcp = (config.mcp as Record<string, unknown> | undefined) ?? {};
  const blockedTools = (mcp.blocked_tools as string[] | undefined) ?? [];

  function toggleToolBlocked(name: string, block: boolean) {
    const next = block
      ? Array.from(new Set([...blockedTools, name]))
      : blockedTools.filter((b) => b !== name);
    onSet({ mcp: { blocked_tools: next } });
  }
  // Only treat the model list as live for the endpoint the sidecar fetched it from.
  const liveModels =
    modelsState.endpoint === currentEndpoint ? modelsState.models : [];

  function refresh() {
    setModelsLoading(true);
    onRefreshModels();
  }

  return (
    <div className="settings">
      <h2>Settings</h2>
      <p className="hint">
        Edits are sent as <code>config.set</code> patches and persisted to{" "}
        <code>~/.config/local-ai-assistant/config.json</code>.
      </p>

      <h3 className="section">LLM</h3>

      <div className="field">
        <label>Endpoint preset</label>
        <select
          value=""
          onChange={(e) => {
            const preset = ENDPOINT_PRESETS.find((p) => p.endpoint === e.target.value);
            if (preset) onSet({ llm: { endpoint: preset.endpoint } });
          }}
        >
          <option value="">— pick a preset —</option>
          {ENDPOINT_PRESETS.map((p) => (
            <option key={p.endpoint} value={p.endpoint}>
              {p.label}
            </option>
          ))}
        </select>
      </div>

      <div className="field">
        <label>Endpoint</label>
        <input
          type="text"
          key={currentEndpoint}
          defaultValue={currentEndpoint}
          onBlur={(e) => {
            if (e.target.value !== currentEndpoint) {
              onSet({ llm: { endpoint: e.target.value } });
            }
          }}
        />
      </div>

      <div className="field">
        <label>API key (Bearer token; leave empty for local)</label>
        <input
          type="password"
          key={String(llm.api_key ?? "")}
          defaultValue={String(llm.api_key ?? "")}
          autoComplete="off"
          onBlur={(e) => onSet({ llm: { api_key: e.target.value } })}
        />
      </div>

      <div className="field">
        <label>
          Model{" "}
          <button
            type="button"
            className="link-btn"
            onClick={refresh}
            disabled={modelsState.loading}
          >
            {modelsState.loading ? "refreshing…" : "refresh"}
          </button>
        </label>
        {liveModels.length > 0 ? (
          <select
            value={currentModel}
            onChange={(e) => onSet({ llm: { model: e.target.value } })}
          >
            {/* Allow the current model even if it's no longer advertised. */}
            {!liveModels.includes(currentModel) && currentModel ? (
              <option value={currentModel}>{currentModel} (not advertised)</option>
            ) : null}
            {liveModels.map((m) => (
              <option key={m} value={m}>
                {m}
              </option>
            ))}
          </select>
        ) : (
          <input
            type="text"
            key={currentModel}
            defaultValue={currentModel}
            placeholder="e.g. mlx-community/Qwen2.5-7B-Instruct-4bit"
            onBlur={(e) => onSet({ llm: { model: e.target.value } })}
          />
        )}
        {modelsState.error ? (
          <span className="field-hint" style={{ color: "#d26a6a" }}>
            list_models failed: {modelsState.error}
          </span>
        ) : liveModels.length === 0 ? (
          <span className="field-hint">
            Endpoint didn't return any models yet. Click <em>refresh</em> after
            the server is up, or type a model ID directly.
          </span>
        ) : null}
      </div>

      <div className="field">
        <label>System prompt</label>
        <input
          type="text"
          key={String(llm.system_prompt ?? "")}
          defaultValue={String(llm.system_prompt ?? "")}
          onBlur={(e) => onSet({ llm: { system_prompt: e.target.value } })}
        />
      </div>

      <h3 className="section">Speech</h3>

      <div className="field">
        <label>STT model (HuggingFace repo)</label>
        <input
          type="text"
          key={String(stt.model ?? "")}
          defaultValue={String(stt.model ?? "")}
          onBlur={(e) => onSet({ stt: { model: e.target.value } })}
        />
        <span className="field-hint">
          Try <code>mlx-community/whisper-medium-mlx</code> (~1.5 GB) for
          better accuracy, or <code>whisper-large-v3-mlx</code> (~3 GB) for
          best. First use downloads the weights.
        </span>
      </div>

      <div className="field">
        <label>TTS model (HuggingFace repo)</label>
        <input
          type="text"
          key={String(tts.model ?? "")}
          defaultValue={String(tts.model ?? "")}
          onBlur={(e) => onSet({ tts: { model: e.target.value } })}
        />
        <span className="field-hint">
          Default: <code>prince-canuma/Kokoro-82M</code>. Reconnect the app
          window after changing.
        </span>
      </div>

      <div className="field">
        <label>TTS voice</label>
        <input
          type="text"
          key={String(tts.voice ?? "")}
          defaultValue={String(tts.voice ?? "")}
          onBlur={(e) => onSet({ tts: { voice: e.target.value } })}
        />
        <span className="field-hint">
          Common Kokoro voices: <code>af_heart</code>, <code>af_alloy</code>,{" "}
          <code>am_adam</code>, <code>bf_alice</code>, <code>bm_george</code>.
        </span>
      </div>

      <h3 className="section">Avatar</h3>

      <div className="field">
        <label>Mode</label>
        <select
          value={avatarMode}
          onChange={(e) => onSet({ avatar: { mode: e.target.value } })}
        >
          <option value="vrm">VRM (3D)</option>
          <option value="stage">Placeholder (colored circle)</option>
        </select>
        <span className="field-hint">{modeHint(avatarMode)}</span>
      </div>

      {avatarMode === "vrm" ? (
        <>
          <FilePathField
            label="VRM model"
            value={String(avatar.vrm_model_url ?? "")}
            placeholder="/models/avatar.vrm or click Browse"
            filters={VRM_FILTERS}
            onCommit={(url) => onSet({ avatar: { vrm_model_url: url } })}
            hint={
              <>
                Drop a <code>.vrm</code> into <code>app/public/models/</code>{" "}
                and reference as <code>/models/&lt;file&gt;.vrm</code>, or
                click <em>Browse…</em> to pick anywhere on disk. Free models
                with permissive licenses live at{" "}
                <code>https://hub.vroid.com</code>; run{" "}
                <code>scripts/fetch-sample-vrm.sh</code> to grab a sample.
              </>
            }
          />

          <div className="field">
            <label>Resting pose</label>
            <select
              value={String(avatar.pose ?? "arms_down")}
              onChange={(e) => onSet({ avatar: { pose: e.target.value } })}
            >
              <optgroup label="Built-in">
                {POSES.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.label}
                  </option>
                ))}
              </optgroup>
              {customPoses.length > 0 ? (
                <optgroup label="Your poses">
                  {customPoses.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.label}
                    </option>
                  ))}
                </optgroup>
              ) : null}
            </select>
            <span className="field-hint">
              {POSES.find((p) => p.id === String(avatar.pose ?? "arms_down"))
                ?.hint ??
                "A custom pose you saved in the Pose tab."}
            </span>
          </div>
        </>
      ) : null}

      <h3 className="section">Tools (MCP)</h3>
      {mcpTools.length === 0 ? (
        <p className="field-hint">
          No MCP tools connected. Servers are configured under{" "}
          <code>mcp.servers</code> in the config file; the bundled{" "}
          <code>demo</code> server provides a few sample tools. Reconnect the
          window after editing servers.
        </p>
      ) : (
        <>
          <p className="field-hint">
            Discovered tools run automatically when the assistant calls them.
            Untick <em>auto-run</em> to block a tool.
          </p>
          {mcpTools.map((tool) => {
            const blocked = blockedTools.includes(tool.name);
            return (
              <div key={tool.name} className="tool-row">
                <div className="tool-head">
                  <span className="tool-name">{tool.name}</span>
                  <label className="tool-toggle">
                    <input
                      type="checkbox"
                      checked={!blocked}
                      onChange={(e) =>
                        toggleToolBlocked(tool.name, !e.target.checked)
                      }
                    />
                    auto-run
                  </label>
                </div>
                {tool.description ? (
                  <div className="tool-desc">
                    {tool.description.split("\n")[0]}
                  </div>
                ) : null}
              </div>
            );
          })}
        </>
      )}

      <details>
        <summary>Raw config (read-only)</summary>
        <pre>{JSON.stringify(config, null, 2)}</pre>
      </details>
    </div>
  );
}

function modeHint(mode: string): string {
  switch (mode) {
    case "stage":
      return "No model needed — a placeholder circle reflects the FSM state.";
    case "vrm":
      return "Pick a .vrm file. Visemes drive the standard VRM blendshape names.";
    default:
      return "";
  }
}
