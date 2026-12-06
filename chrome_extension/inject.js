(function () {
  const SHOPEE_KEYWORDS = [
    '/api/v4/search/search_items',
    '/api/v4/pdp/get_pc',
    '/api/v4/item/get'
  ];
  const ALI_KEYWORDS = [
    'mtop.taobao.wsearch',
    'h5api.m.taobao.com',
    'h5api.m.1688.com',
    'search.1688.com'
  ];

  function detectPlatform() {
    const h = window.location.hostname;
    if (h.includes('shopee.tw')) return 'shopee';
    if (h.includes('1688.com')) return '1688';
    if (h.includes('tmall.com')) return 'tmall';
    if (h.includes('taobao.com')) return 'taobao';
    return 'unknown';
  }

  function extractAliItemsFromJson(data, platform) {
    const list =
      data?.data?.itemsArray ||
      data?.data?.offerList ||
      data?.mods?.itemlist?.data?.auctions ||
      [];
    if (!Array.isArray(list)) return [];
    return list
      .map((it) => {
        const id = String(it.item_id || it.nid || it.offerId || it.id || '');
        const title = String(it.title || it.subject || it.raw_title || '').replace(/<[^>]+>/g, '').trim();
        const rawPrice = String(it.price || it.view_price || it.priceInfo?.price || '0').replace(/[^\d.]/g, '');
        const price = parseFloat(rawPrice) || 0;
        const pic = it.pic_path || it.pic_url || it.imageUrl || '';
        const url =
          it.detail_url ||
          it.auctionURL ||
          (platform === '1688'
            ? `https://detail.1688.com/offer/${id}.html`
            : `https://item.taobao.com/item.htm?id=${id}`);
        return {
          source_item_id: id,
          title,
          price,
          currency: 'CNY',
          url: url.startsWith('//') ? `https:${url}` : url,
          image_url: pic ? (pic.startsWith('//') ? `https:${pic}` : pic) : null,
          store_name: it.nick || it.companyName || null,
          is_official_or_direct: Boolean(it.isTmall || platform === 'tmall')
        };
      })
      .filter((x) => x.source_item_id && x.title && x.price > 0);
  }

  function handleResponse(reqUrl, data) {
    const platform = detectPlatform();
    if (platform === 'shopee' && SHOPEE_KEYWORDS.some((k) => reqUrl.includes(k))) {
      window.postMessage(
        { type: 'SHOPEE_ARBITRAGE_CAPTURE', platform: 'shopee', endpoint: reqUrl, sourceUrl: window.location.href, payload: data },
        '*'
      );
    } else if (platform !== 'shopee' && ALI_KEYWORDS.some((k) => reqUrl.includes(k))) {
      const items = extractAliItemsFromJson(data, platform);
      if (items.length > 0) {
        window.postMessage(
          { type: 'SOURCE_ARBITRAGE_CAPTURE', platform, items },
          '*'
        );
      }
    }
  }

  const origFetch = window.fetch;
  window.fetch = async function (...args) {
    const response = await origFetch.apply(this, args);
    try {
      const reqUrl = typeof args[0] === 'string' ? args[0] : args[0]?.url || '';
      if (response.ok) {
        response.clone().json().then((data) => handleResponse(reqUrl, data)).catch(() => {});
      }
    } catch (_) {}
    return response;
  };

  const origOpen = XMLHttpRequest.prototype.open;
  const origSend = XMLHttpRequest.prototype.send;
  XMLHttpRequest.prototype.open = function (method, url, ...rest) {
    this.__arbitrageUrl = url;
    return origOpen.call(this, method, url, ...rest);
  };
  XMLHttpRequest.prototype.send = function (...args) {
    this.addEventListener('load', function () {
      try {
        if (this.status === 200 && this.__arbitrageUrl) {
          const data = JSON.parse(this.responseText);
          handleResponse(this.__arbitrageUrl, data);
        }
      } catch (_) {}
    });
    return origSend.apply(this, args);
  };
})();
