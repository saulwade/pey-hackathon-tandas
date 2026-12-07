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

// Reglas de reescritura autorreparables: en Playground las reglas guardadas a veces no incluyen los endpoints de
// WooCommerce (order-pay, order-received) y /checkout/order-pay/N/ caía en la portada sin mostrar el QR
// (visto el 7 dic 2026). Si faltan, se regeneran ya con los endpoints registrados (prioridad 99 en init).
add_action(
	'init',
	function () {
		$rules = get_option( 'rewrite_rules' );
		if ( is_array( $rules ) && false !== strpos( implode( ' ', array_keys( $rules ) ), 'order-pay' ) ) {
			return;
		}
		flush_rewrite_rules( false );
	},
	99
);
