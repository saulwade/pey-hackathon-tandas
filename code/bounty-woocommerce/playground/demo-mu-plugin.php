<?php
/**
 * Plugin Name: Tienda demo CoDi (solo WordPress Playground)
 * Description: Ajustes de la demo pública: un producto por carrito (el backend tiene tope de $1 MXN por cobro) y aviso visible.
 *
 * Lo instala el blueprint en wp-content/mu-plugins/. NO forma parte del plugin pey-codi-gateway.
 *
 * @package PeyCoDiGateway
 */

if ( ! defined( 'ABSPATH' ) ) {
	exit;
}

// Un solo producto por pedido: así el total nunca pasa el tope por cobro del backend de la demo.
add_filter(
	'woocommerce_add_to_cart_validation',
	function ( $passed ) {
		if ( $passed && function_exists( 'WC' ) && WC()->cart && ! WC()->cart->is_empty() ) {
			WC()->cart->empty_cart();
		}
		return $passed;
	},
	1
);

// Aviso arriba de todas las páginas de la tienda.
add_action(
	'wp_body_open',
	function () {
		echo '<div style="background:#1d2327;color:#fff;text-align:center;padding:.5em 1em;font:14px/1.4 system-ui,sans-serif">'
			. esc_html__( 'Tienda de demostración del plugin Pey CoDi Gateway · los cobros son reales y de $1 MXN o menos · el dinero llega al equipo Tanda Clara', 'pey-codi-gateway' )
			. '</div>';
	}
);

// Reglas de reescritura: el setup del blueprint las regenera antes de que WooCommerce registre sus endpoints
// (order-pay, order-received), y entonces /checkout/order-pay/N/ caía en la portada y nunca se veía el QR.
// Se regeneran una sola vez, ya con WooCommerce cargado (verificado en Playground el 7 dic 2026).
add_action(
	'init',
	function () {
		if ( get_option( 'tc_demo_rewrite_v1' ) ) {
			return;
		}
		flush_rewrite_rules( false );
		update_option( 'tc_demo_rewrite_v1', 1, true );
	},
	99
);
