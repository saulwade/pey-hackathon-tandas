/* Sondeo del estado del pago CoDi. Usa nonce + order key; nunca ve el token de la tienda. */
( function () {
	var C = window.PeyCoDi;
	if ( ! C ) {
		return;
	}
	var statusEl = document.getElementById( 'pey-codi-status' );
	var renewBtn = document.getElementById( 'pey-codi-renew' );
	var qrEl = document.getElementById( 'pey-codi-qr' );
	var delay = 4000;
	var stopped = false;

	function say( text ) {
		if ( statusEl ) {
			statusEl.textContent = text; // textContent: sin HTML.
		}
	}

	function post( action ) {
		var body = new URLSearchParams( { action: action, order: String( C.orderId ), key: C.key, nonce: C.nonce } );
		return fetch( C.ajaxUrl, { method: 'POST', credentials: 'same-origin', body: body } ).then( function ( r ) {
			return r.json();
		} );
	}

	function tick() {
		if ( stopped ) {
			return;
		}
		post( 'pey_codi_status' ).then( function ( d ) {
			var s = d && d.status;
			if ( s === 'paid' ) {
				stopped = true;
				say( C.i18n.paid );
				window.location.assign( C.redirect );
			} else if ( s === 'review' ) {
				stopped = true;
				say( C.i18n.review );
			} else if ( s === 'expired' ) {
				stopped = true;
				say( C.i18n.expired );
				if ( qrEl ) {
					qrEl.style.opacity = '0.25';
				}
				if ( renewBtn ) {
					renewBtn.hidden = false;
				}
			} else if ( s === 'forbidden' || s === 'error' ) {
				stopped = true;
				say( C.i18n.error );
			} else {
				delay = Math.min( delay + 500, 10000 );
				setTimeout( tick, delay );
			}
		} ).catch( function () {
			delay = Math.min( delay * 2, 20000 );
			setTimeout( tick, delay );
		} );
	}

	if ( renewBtn ) {
		renewBtn.addEventListener( 'click', function () {
			renewBtn.disabled = true;
			say( C.i18n.renewing );
			post( 'pey_codi_renew' ).then( function () {
				window.location.reload();
			} ).catch( function () {
				renewBtn.disabled = false;
				say( C.i18n.error );
			} );
		} );
	}
	setTimeout( tick, 2000 );
} )();
