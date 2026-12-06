(function () {
  const DEFAULT_ENDPOINT = 'http://127.0.0.1:8765/api/shopee/ingest';

  function showToast(text, isError = false) {
    const toast = document.createElement('div');
    toast.textContent = text;
    Object.assign(toast.style, {
      position: 'fixed',
      bottom: '20px',
      right: '20px',
      zIndex: '999999',
      padding: '10px 14px',
      borderRadius: '8px',
      fontSize: '13px',
      color: '#fff',
      backgroundColor: isError ? '#d93025' : '#188038',
      boxShadow: '0 4px 12px rgba(0,0,0,0.2)'
    });
    document.body?.appendChild(toast);
    setTimeout(() => toast.remove(), 2600);
  }

  window.addEventListener('message', (event) => {
    if (event.source !== window) return;
    const msg = event.data;
    if (!msg) return;

    const isShopee = msg.type === 'SHOPEE_ARBITRAGE_CAPTURE';
    const isSource = msg.type === 'SOURCE_ARBITRAGE_CAPTURE';
    if (!isShopee && !isSource) return;

    chrome.storage.local.get({ enabled: true, receiverUrl: DEFAULT_ENDPOINT }, async (cfg) => {
      if (!cfg.enabled) return;
      const baseOrigin = cfg.receiverUrl.replace(/\/api\/.*$/, '');
      const targetUrl = isShopee
        ? `${baseOrigin}/api/shopee/ingest`
        : `${baseOrigin}/api/source/ingest`;
      const body = isShopee
        ? { source_url: msg.sourceUrl || '', endpoint: msg.endpoint || '', payload: msg.payload }
        : { platform: msg.platform, items: msg.items };

      try {
        const res = await fetch(targetUrl, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(body)
        });
        if (res.ok) {
          const json = await res.json();
          const label = isShopee ? '蝦皮' : msg.platform;
          showToast(`已推送 ${json.saved_count} 筆 ${label} 商品至本地資料庫`);
        }
      } catch (err) {
        showToast('無法連線本地接收端 (請確認 receiver 已啟動)', true);
      }
    });
  });
})();
