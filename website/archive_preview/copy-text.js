"use strict";
const button = document.querySelector(".copy-text");
if (button && navigator.clipboard) {
  button.hidden = false;
  button.addEventListener("click", async () => {
    const content = document.querySelector("#export-text");
    const status = document.querySelector(".copy-result");
    try {
      await navigator.clipboard.writeText(content.textContent);
      status.textContent = "Copied.";
    } catch {
      const range = document.createRange();
      range.selectNodeContents(content);
      const selection = getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
      status.textContent = "Text selected. Use your copy shortcut.";
    }
  });
}
