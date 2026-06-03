// Native file picker that works inside the Tauri WebView. Falls back to a
// hidden <input type="file"> in non-Tauri contexts (Vite preview, plain
// browser) so the same UI works in both.
//
// Returns a URL the WebView can fetch:
//   - Inside Tauri: `asset://...` (deterministic, persists across restarts)
//   - In a plain browser: `blob:...` (session-scoped, won't survive reload)
//
// Callers can save the returned URL straight to config — Tauri's asset URL
// is stable, and the blob fallback is acceptable for dev mode where the
// real flow is exercised inside the bundled app anyway.

export interface PickFilter {
  name: string;
  extensions: string[];
}

function isInTauri(): boolean {
  return typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;
}

async function pickViaTauri(filters: PickFilter[]): Promise<string | null> {
  const [{ open }, { convertFileSrc }] = await Promise.all([
    import("@tauri-apps/plugin-dialog"),
    import("@tauri-apps/api/core"),
  ]);
  const result = await open({ multiple: false, filters });
  if (typeof result !== "string") return null;
  return convertFileSrc(result);
}

function pickViaBrowser(filters: PickFilter[]): Promise<string | null> {
  return new Promise((resolve) => {
    const accept = filters
      .flatMap((f) => f.extensions.map((ext) => `.${ext}`))
      .join(",");
    const input = document.createElement("input");
    input.type = "file";
    input.accept = accept;
    input.style.display = "none";
    // Some browsers only fire `change` if the input is in the DOM.
    document.body.appendChild(input);
    let resolved = false;
    const finish = (url: string | null) => {
      if (resolved) return;
      resolved = true;
      input.remove();
      resolve(url);
    };
    input.addEventListener("change", () => {
      const file = input.files?.[0];
      if (!file) {
        finish(null);
        return;
      }
      finish(URL.createObjectURL(file));
    });
    // No reliable "cancel" event across browsers — leave the input attached
    // and let GC handle it if the user dismisses without choosing.
    input.click();
  });
}

export async function pickFileUrl(filters: PickFilter[]): Promise<string | null> {
  if (isInTauri()) {
    try {
      return await pickViaTauri(filters);
    } catch (err) {
      console.warn("Tauri dialog failed, falling back to <input>:", err);
    }
  }
  return pickViaBrowser(filters);
}
