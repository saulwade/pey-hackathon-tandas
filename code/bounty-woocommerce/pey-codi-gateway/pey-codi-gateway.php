<?php
/**
 * Plugin Name: Pey CoDi Gateway (hackatón, SIN PROBAR en WordPress real)
 * Description: Pasarela WooCommerce que cobra con QR CoDi vía un backend propio (AWS Lambda + API Gateway + DynamoDB) que habla con la API de Pey.
 * Version: 0.1.0
 * Requires Plugins: woocommerce
 */
if ( ! defined( 'ABSPATH' ) ) { exit; }

add_filter( 'woocommerce_payment_gateways', function ( $gateways ) { $gateways[] = 'WC_Gateway_Pey_CoDi'; return $gateways; } );

add_action( 'plugins_loaded', function () {
	if ( ! class_exists( 'WC_Payment_Gateway' ) ) { return; }

	class WC_Gateway_Pey_CoDi extends WC_Payment_Gateway {
		public function __construct() {
			$this->id                 = 'pey_codi';
			$this->method_title       = 'CoDi (Pey)';
			$this->method_description = 'Cobra con QR CoDi. Requiere el backend desplegado (ver docs/09).';
			$this->has_fields         = false;
			$this->init_form_fields();
			$this->init_settings();
			$this->title   = $this->get_option( 'title', 'Pagar con CoDi' );
			$this->enabled = $this->get_option( 'enabled' );
			add_action( 'woocommerce_update_options_payment_gateways_' . $this->id, array( $this, 'process_admin_options' ) );
			add_action( 'woocommerce_receipt_' . $this->id, array( $this, 'receipt_page' ) );
			add_action( 'wp_ajax_pey_codi_status', array( $this, 'ajax_status' ) );
			add_action( 'wp_ajax_nopriv_pey_codi_status', array( $this, 'ajax_status' ) );
		}

		public function init_form_fields() {
			$this->form_fields = array(
				'enabled'     => array( 'title' => 'Activar', 'type' => 'checkbox', 'default' => 'no' ),
				'title'       => array( 'title' => 'Título', 'type' => 'text', 'default' => 'Pagar con CoDi' ),
				'api_base'    => array( 'title' => 'URL del backend (ApiUrl de CDK, https)', 'type' => 'text' ),
				'store_id'    => array( 'title' => 'Store ID', 'type' => 'text' ),
				'store_token' => array( 'title' => 'Store token', 'type' => 'password' ),
			);
		}

		private function call( $method, $path, $body = null ) {
			$base = untrailingslashit( $this->get_option( 'api_base' ) );
			if ( 0 !== strpos( $base, 'https://' ) ) { return new WP_Error( 'pey', 'api_base debe ser https' ); }
			$args = array(
				'method'  => $method,
				'timeout' => 20,
				'headers' => array(
					'content-type'  => 'application/json',
					'x-store-id'    => $this->get_option( 'store_id' ),
					'x-store-token' => $this->get_option( 'store_token' ),
				),
			);
			if ( null !== $body ) { $args['body'] = wp_json_encode( $body ); }
			$res = wp_remote_request( $base . $path, $args );
			if ( is_wp_error( $res ) ) { return $res; }
			$code = wp_remote_retrieve_response_code( $res );
			$data = json_decode( wp_remote_retrieve_body( $res ), true );
			if ( $code < 200 || $code >= 300 || ! is_array( $data ) ) { return new WP_Error( 'pey', 'Error del backend (' . $code . ')' ); }
			return $data;
		}

		public function process_payment( $order_id ) {
			$order = wc_get_order( $order_id );
			$data  = $this->call( 'POST', '/orders', array(
				'amountMxn'   => (float) $order->get_total(),
				'reference'   => 'WC-' . $order->get_order_number(),
				'description' => 'Pedido ' . $order->get_order_number(),
			) );
			if ( is_wp_error( $data ) ) {
				wc_add_notice( 'No se pudo generar el cobro CoDi. Intenta de nuevo.', 'error' );
				return array( 'result' => 'failure' );
			}
			$order->update_meta_data( '_pey_order_id', sanitize_text_field( $data['orderId'] ) );
			$order->update_meta_data( '_pey_qr_image', isset( $data['qrImage'] ) ? sanitize_text_field( $data['qrImage'] ) : '' );
			$order->update_meta_data( '_pey_qr_string', sanitize_text_field( $data['qrString'] ) );
			$order->update_status( 'pending', 'Esperando pago CoDi.' );
			$order->save();
			return array( 'result' => 'success', 'redirect' => $order->get_checkout_payment_url( true ) );
		}

		public function receipt_page( $order_id ) {
			$order = wc_get_order( $order_id );
			$img   = $order->get_meta( '_pey_qr_image' );
			echo '<p>Escanea el QR con la app de tu banco (CoDi). Total: ' . wp_kses_post( $order->get_formatted_order_total() ) . '</p>';
			if ( $img ) { echo '<img alt="QR CoDi" style="max-width:280px" src="data:image/png;base64,' . esc_attr( $img ) . '">'; }
			echo '<p id="pey-status">Esperando pago…</p>';
			$ajax = array( 'url' => admin_url( 'admin-ajax.php' ), 'order' => $order_id, 'key' => $order->get_order_key(), 'redirect' => $this->get_return_url( $order ) );
			echo '<script>const PEY=' . wp_json_encode( $ajax ) . ';(function t(){fetch(PEY.url+"?action=pey_codi_status&order="+PEY.order+"&key="+encodeURIComponent(PEY.key)).then(r=>r.json()).then(d=>{if(d.status==="paid"){location.href=PEY.redirect}else if(d.status==="expired"){document.getElementById("pey-status").textContent="El QR expiró; vuelve a intentar."}else{setTimeout(t,4000)}}).catch(()=>setTimeout(t,6000))})();</script>';
		}

		public function ajax_status() {
			$order = wc_get_order( absint( $_GET['order'] ?? 0 ) );
			$key   = sanitize_text_field( wp_unslash( $_GET['key'] ?? '' ) );
			if ( ! $order || ! hash_equals( $order->get_order_key(), $key ) || 'pey_codi' !== $order->get_payment_method() ) { wp_send_json( array( 'status' => 'error' ), 403 ); }
			if ( $order->is_paid() ) { wp_send_json( array( 'status' => 'paid' ) ); }
			$data = $this->call( 'GET', '/orders/' . rawurlencode( $order->get_meta( '_pey_order_id' ) ) );
			if ( is_wp_error( $data ) ) { wp_send_json( array( 'status' => 'pending' ) ); }
			// El monto lo decide el servidor: solo se acredita si el backend confirma pago por el total del pedido.
			if ( 'paid' === $data['status'] && abs( (float) $data['amountMxn'] - (float) $order->get_total() ) < 0.01 ) {
				$order->payment_complete( sanitize_text_field( $data['trackingKey'] ?? '' ) );
				$order->add_order_note( 'Pagado con CoDi. Clave de rastreo: ' . sanitize_text_field( $data['trackingKey'] ?? 'n/d' ) );
			}
			wp_send_json( array( 'status' => 'paid' === $data['status'] ? 'paid' : $data['status'] ) );
		}
	}
} );
