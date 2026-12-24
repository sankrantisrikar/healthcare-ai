// Talks to the local server. In the replay the same calls are answered from replay.json.
export const REPLAY = document.querySelector("meta[name=app-mode]").content === "replay";
let recording;

const load = () => (recording ??= fetch("replay.json").then((r) => {
  if (!r.ok) throw new Error("The recording could not be loaded. Reload the page.");
  return r.json();
}));
export const recordedAt = async () => { try { return (await load()).recorded_at.slice(0, 10); } catch { return "an earlier day"; } };
export const requestKey = (method, path, body) => `${method} ${path}${body ? ` ${JSON.stringify(body)}` : ""}`;

export async function api(method, path, body) {
  let status, content;
  if (REPLAY) {
    const saved = (await load()).responses[requestKey(method, path, body)];
    if (!saved) throw new Error("This is not part of the recording. Run the app on your computer to try it.");
    ({ status, content } = saved);
    content = structuredClone(content);
  } else {
    let response;
    try {
      response = await fetch(path, { method, body: body instanceof Blob ? body : body && JSON.stringify(body) });
      content = await response.json();
    } catch {
      throw new Error("The server did not answer. Check that it is still running, then try again.");
    }
    ({ status } = response);
  }
  if (status >= 400) throw Object.assign(new Error(content.error), { status });
  return content;
}
