const DEFAULT_ENDPOINT = 'http://127.0.0.1:8765/api/shopee/ingest';

const enabledEl = document.getElementById('enabled');
const urlEl = document.getElementById('receiverUrl');
const statusEl = document.getElementById('status');

chrome.storage.local.get({ enabled: true, receiverUrl: DEFAULT_ENDPOINT }, (cfg) => {
  enabledEl.checked = cfg.enabled;
  urlEl.value = cfg.receiverUrl;
});

document.getElementById('saveBtn').addEventListener('click', () => {
  chrome.storage.local.set(
    {
      enabled: enabledEl.checked,
      receiverUrl: urlEl.value.trim() || DEFAULT_ENDPOINT
    },
    () => {
      statusEl.textContent = '設定已儲存';
      setTimeout(() => (statusEl.textContent = ''), 1500);
    }
  );
});
