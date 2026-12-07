// Bloque compartido: pide al backend el QR CoDi del pedido y lo muestra con el componente nativo <s-qr-code>.
// Autenticación: session token de Shopify (JWT HS256 firmado con el client secret; el backend verifica dest/aud/exp)
// + número de confirmación del pedido (aleatorio; solo lo ve quien compró). Sin datos personales.
import {useEffect, useState} from 'preact/hooks';

const POLL_MS = 8000;
const MAX_POLLS = 225; // ~30 min; después basta recargar la página

function money(mxn) {
  const n = Number(mxn);
  return Number.isFinite(n)
    ? n.toLocaleString('es-MX', {style: 'currency', currency: 'MXN'})
    : '';
}

export function CodiPayment({orderId, confirmation}) {
  const backend = String(shopify.settings.value?.backend_url || '').trim();
  const [data, setData] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!orderId || !confirmation || !/^https:\/\//.test(backend)) return undefined;
    let stopped = false;
    let polls = 0;
    let timer = null;

    async function load() {
      polls += 1;
      try {
        const token = await shopify.sessionToken.get();
        const url = `${backend}?order=${encodeURIComponent(orderId)}&c=${encodeURIComponent(confirmation)}`;
        const res = await fetch(url, {headers: {Authorization: `Bearer ${token}`}});
        const body = await res.json();
        if (stopped) return;
        if (!res.ok) {
          // 401/404: no es nuestro pedido o aún no llega; 503: Pey/Shopify no disponible -> reintentar
          setError(res.status >= 500 ? 'temporal' : 'no_disponible');
        } else {
          setError('');
          setData(body);
          if (body.status !== 'pending') return; // pagado, cancelado o no es CoDi: no sondear más
        }
      } catch (e) {
        if (!stopped) setError('temporal');
      }
      if (!stopped && polls < MAX_POLLS) timer = setTimeout(load, POLL_MS);
    }

    load();
    return () => {
      stopped = true;
      if (timer) clearTimeout(timer);
    };
  }, [orderId, confirmation, backend]);

  if (!data || data.status === 'not_applicable') {
    if (error === 'temporal') {
      return (
        <s-banner tone="warning" heading="Pago con CoDi">
          Estamos preparando tu código QR. Esta sección se actualiza sola.
        </s-banner>
      );
    }
    return null; // el pedido no se paga con CoDi (u otra tienda): no mostramos nada
  }

  if (data.status === 'paid') {
    return (
      <s-banner tone="success" heading="Pago CoDi recibido">
        Recibimos tu pago de {money(data.amountMxn)} para el pedido {data.orderName}. ¡Gracias!
      </s-banner>
    );
  }

  if (data.status === 'cancelled') {
    return (
      <s-banner tone="critical" heading="Pedido cancelado">
        Este pedido fue cancelado. No pagues el código QR anterior.
      </s-banner>
    );
  }

  return (
    <s-section heading="Paga tu pedido con CoDi">
      <s-stack gap="base">
        <s-text>
          Total a pagar: <s-text type="strong">{money(data.amountMxn)}</s-text> · Pedido {data.orderName}
        </s-text>
        {data.qrString ? (
          <s-qr-code
            content={data.qrString}
            accessibilityLabel="Código QR CoDi para pagar tu pedido desde la app de tu banco"
            border="base"
          />
        ) : null}
        <s-unordered-list>
          <s-list-item>Abre la app de tu banco y elige CoDi o «Pagar con QR».</s-list-item>
          <s-list-item>Escanea el código y confirma. El dinero llega por SPEI en segundos.</s-list-item>
          <s-list-item>Esta sección cambia a «Pago recibido» automáticamente.</s-list-item>
        </s-unordered-list>
        {data.payUrl ? (
          <s-link href={data.payUrl}>
            ¿Estás en tu celular? Abre el QR en otra pantalla
          </s-link>
        ) : null}
        <s-text color="subdued">
          El código vence en 1 hora; si vence, al recargar se genera uno nuevo.
        </s-text>
      </s-stack>
    </s-section>
  );
}
