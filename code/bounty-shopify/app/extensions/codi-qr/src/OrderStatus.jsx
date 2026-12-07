// Target: customer-account.order-status.block.render (página de estado del pedido; enlazada desde el correo
// de confirmación con {{ order.order_status_url }}).
// shopify.order.value = {id: "gid://shopify/Order/…", name: "#1001", confirmationNumber, …}
import '@shopify/ui-extensions/preact';
import {render} from 'preact';
import {CodiPayment} from './CodiPayment.jsx';

export default async () => {
  render(<OrderStatus />, document.body);
};

function OrderStatus() {
  const order = shopify.order.value;
  return <CodiPayment orderId={order?.id} confirmation={order?.confirmationNumber} />;
}
