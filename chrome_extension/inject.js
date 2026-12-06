(function () {
  const TARGET_KEYWORDS = [
    '/api/v4/search/search_items',
    '/api/v4/pdp/get_pc',
    '/api/v4/item/get'
  ];

  function isTargetUrl(url) {
    return typeof url === 'string' && TARGET_KEYWORDS.some((k) => url.includes(k));
  }

  function emitPayload(endpoint, payload) {
    window.postMessage(
      {
        type: 'SHOPEE_ARBITRAGE_CAPTURE',
        endpoint,
        sourceUrl: window.location.href,
        payload
      },
      '*'
    );
  }

  // Intercept fetch
  const origFetch = window.fetch;
  window.fetch = async function (...args) {
    const response = await origFetch.apply(this, args);
    try {
      const reqUrl = typeof args[0] === 'string' ? args[0] : args[0]?.url || '';
      if (isTargetUrl(reqUrl) && response.ok) {
        const clone = response.clone();
        clone.json().then((data) => emitPayload(reqUrl, data)).catch(() => {});
      }
    } catch (_) {}
    return response;
  };

  // Intercept XMLHttpRequest
  const origOpen = XMLHttpRequest.prototype.open;
  const origSend = XMLHttpRequest.prototype.send;
  XMLHttpRequest.prototype.open = function (method, url, ...rest) {
    this.__arbitrageUrl = url;
    return origOpen.call(this, method, url, ...rest);
  };
  XMLHttpRequest.prototype.send = function (...args) {
    this.addEventListener('load', function () {
      try {
        if (isTargetUrl(this.__arbitrageUrl) && this.status === 200) {
          const data = JSON.parse(this.responseText);
          emitPayload(this.__arbitrageUrl, data);
        }
      } catch (_) {}
    });
    return origSend.apply(this, args);
  };
})();
