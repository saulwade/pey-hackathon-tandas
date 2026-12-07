<?php
/**
 * Integración con el checkout de bloques de WooCommerce.
 *
 * @package PeyCoDiGateway
 */

if ( ! defined( 'ABSPATH' ) ) {
	exit;
}

use Automattic\WooCommerce\Blocks\Payments\Integrations\AbstractPaymentMethodType;

/**
 * Registra "CoDi (Pey)" en el checkout de bloques. El pago se procesa igual que en el clásico
 * (process_payment → redirección a la página con el QR).
 */
final class Pey_CoDi_Blocks extends AbstractPaymentMethodType {

	/**
	 * Nombre del método.
	 *
	 * @var string
	 */
	protected $name = 'pey_codi';

	/**
	 * Carga ajustes.
	 */
	public function initialize() {
		$this->settings = get_option( 'woocommerce_pey_codi_settings', array() );
	}

	/**
	 * ¿Disponible? (la pasarela hace la validación completa en is_available()).
	 *
	 * @return bool
	 */
	public function is_active() {
		$gateways = WC()->payment_gateways() ? WC()->payment_gateways()->payment_gateways() : array();
		return isset( $gateways['pey_codi'] ) && $gateways['pey_codi']->is_available();
	}

	/**
	 * Script del lado del cliente (sin compilación).
	 *
	 * @return string[]
	 */
	public function get_payment_method_script_handles() {
		wp_register_script(
			'pey-codi-blocks',
			PEY_CODI_URL . 'assets/js/pey-codi-blocks.js',
			array( 'wc-blocks-registry', 'wc-settings', 'wp-element', 'wp-html-entities' ),
			PEY_CODI_VERSION,
			true
		);
		return array( 'pey-codi-blocks' );
	}

	/**
	 * Datos para el script (solo textos públicos; nunca el token).
	 *
	 * @return array
	 */
	public function get_payment_method_data() {
		return array(
			'title'       => $this->get_setting( 'title', __( 'Pagar con CoDi', 'pey-codi-gateway' ) ),
			'description' => $this->get_setting( 'description', '' ),
			'supports'    => array( 'products' ),
		);
	}
}
