// Target: purchase.thank-you.block.render
// shopify.orderConfirmation.value = {order: {id: "gid://shopify/Order/…"}, number: "<número de confirmación>", isFirstOrder}
import '@shopify/ui-extensions/preact';
import {render} from 'preact';
import {CodiPayment} from './CodiPayment.jsx';

export default async () => {
  render(<ThankYou />, document.body);
};

function ThankYou() {
  const oc = shopify.orderConfirmation.value;
  return <CodiPayment orderId={oc?.order?.id} confirmation={oc?.number} />;
}
