// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Biobodinc. Part of MyAI Academy.
/** Stop a dropped file from replacing the app.
 *
 * `tauri.conf.json` sets `dragDropEnabled: false`, which hands drag and drop to the
 * platform webview rather than to Tauri. Left alone, the webview does what a browser
 * does with a dropped file: it navigates to it. The app is then simply gone - this is a
 * single window with no address bar and no way back, so the only cure is to quit and
 * start again. Cancelling both events is what tells the webview not to.
 *
 * Nothing in the app accepts drops yet. If Knowledge grows a drop target, it can call
 * `preventDefault` on its own events; this guard only covers what reaches `window`.
 */
export function guardAgainstDroppedFiles(target: Pick<Window, "addEventListener"> = window): void {
  const cancel = (event: Event) => {
    event.preventDefault();
  };
  target.addEventListener("dragover", cancel);
  target.addEventListener("drop", cancel);
}
