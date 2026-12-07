<?php
/**
 * Limpieza al desinstalar: borra ajustes (incluido el token de tienda) y candados/transients propios.
 * NO borra los metadatos de pedidos (son historial contable de la tienda).
 *
 * @package PeyCoDiGateway
 */

if ( ! defined( 'WP_UNINSTALL_PLUGIN' ) ) {
	exit;
}

delete_option( 'woocommerce_pey_codi_settings' );
delete_option( 'pey_codi_site_key' );

global $wpdb;
// phpcs:ignore WordPress.DB.DirectDatabaseQuery
$wpdb->query(
	$wpdb->prepare(
		"DELETE FROM {$wpdb->options} WHERE option_name LIKE %s OR option_name LIKE %s OR option_name LIKE %s",
		$wpdb->esc_like( 'pey_codi_lock_' ) . '%',
		$wpdb->esc_like( '_transient_pey_codi_poll_' ) . '%',
		$wpdb->esc_like( '_transient_timeout_pey_codi_poll_' ) . '%'
	)
);
