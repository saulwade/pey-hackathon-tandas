<?php
/**
 * Plugin Name:          Pey CoDi Gateway
 * Description:          Cobra en WooCommerce con QR CoDi vía tu propio backend (AWS CDK: Lambda + API Gateway + DynamoDB) que habla con la API de Pey.
 * Version:              0.3.0
 * Author:               Equipo Tanda Clara
 * License:              GPLv2 or later
 * Text Domain:          pey-codi-gateway
 * Domain Path:          /languages
 * Requires at least:    6.5
 * Requires PHP:         7.4
 * Requires Plugins:     woocommerce
 * WC requires at least: 8.0
 * WC tested up to:      11.3
 *
 * @package PeyCoDiGateway
 */

if ( ! defined( 'ABSPATH' ) ) {
	exit;
}

define( 'PEY_CODI_VERSION', '0.3.0' );
define( 'PEY_CODI_FILE', __FILE__ );
define( 'PEY_CODI_DIR', plugin_dir_path( __FILE__ ) );
define( 'PEY_CODI_URL', plugin_dir_url( __FILE__ ) );

require_once PEY_CODI_DIR . 'includes/class-pey-codi-logic.php';

// Compatibilidad declarada: HPOS (tablas de pedidos propias) y checkout de bloques.
add_action(
	'before_woocommerce_init',
	function () {
		if ( class_exists( '\Automattic\WooCommerce\Utilities\FeaturesUtil' ) ) {
			\Automattic\WooCommerce\Utilities\FeaturesUtil::declare_compatibility( 'custom_order_tables', PEY_CODI_FILE, true );
			\Automattic\WooCommerce\Utilities\FeaturesUtil::declare_compatibility( 'cart_checkout_blocks', PEY_CODI_FILE, true );
		}
	}
);

add_action(
	'init',
	function () {
		load_plugin_textdomain( 'pey-codi-gateway', false, dirname( plugin_basename( PEY_CODI_FILE ) ) . '/languages' );
	}
);

add_action(
	'plugins_loaded',
	function () {
		if ( ! class_exists( 'WC_Payment_Gateway' ) ) {
			return;
		}
		require_once PEY_CODI_DIR . 'includes/class-wc-gateway-pey-codi.php';

		add_filter(
			'woocommerce_payment_gateways',
			function ( $gateways ) {
				$gateways[] = 'WC_Gateway_Pey_CoDi';
				return $gateways;
			}
		);

		// AJAX del sondeo: los manejadores viven en la pasarela (nonce + order key + dueño).
		$ajax = function ( $method ) {
			return function () use ( $method ) {
				$gateways = WC()->payment_gateways() ? WC()->payment_gateways()->payment_gateways() : array();
				$gw       = $gateways[ WC_Gateway_Pey_CoDi::ID ] ?? new WC_Gateway_Pey_CoDi();
				$gw->$method();
			};
		};
		foreach ( array( 'pey_codi_status' => 'ajax_status', 'pey_codi_renew' => 'ajax_renew' ) as $action => $method ) {
			add_action( 'wp_ajax_' . $action, $ajax( $method ) );
			add_action( 'wp_ajax_nopriv_' . $action, $ajax( $method ) );
		}
	}
);

// Estilos de la caja del QR en <head> (páginas de pago y de "gracias"); render_qr_box() los encola de respaldo.
add_action(
	'wp_enqueue_scripts',
	function () {
		if ( function_exists( 'is_checkout_pay_page' ) && ( is_checkout_pay_page() || is_order_received_page() ) ) {
			wp_enqueue_style( 'pey-codi', PEY_CODI_URL . 'assets/css/pey-codi.css', array(), PEY_CODI_VERSION );
		}
	}
);

// Checkout de bloques.
add_action(
	'woocommerce_blocks_loaded',
	function () {
		if ( ! class_exists( '\Automattic\WooCommerce\Blocks\Payments\Integrations\AbstractPaymentMethodType' ) ) {
			return;
		}
		require_once PEY_CODI_DIR . 'includes/class-pey-codi-blocks.php';
		add_action(
			'woocommerce_blocks_payment_method_type_registration',
			function ( $registry ) {
				$registry->register( new Pey_CoDi_Blocks() );
			}
		);
	}
);

// Enlace a ajustes en la lista de plugins.
add_filter(
	'plugin_action_links_' . plugin_basename( PEY_CODI_FILE ),
	function ( $links ) {
		$url = admin_url( 'admin.php?page=wc-settings&tab=checkout&section=pey_codi' );
		array_unshift( $links, '<a href="' . esc_url( $url ) . '">' . esc_html__( 'Ajustes', 'pey-codi-gateway' ) . '</a>' );
		return $links;
	}
);
