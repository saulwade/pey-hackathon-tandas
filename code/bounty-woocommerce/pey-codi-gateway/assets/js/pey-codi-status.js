/* Sondeo del estado del pago CoDi. Usa nonce + order key; nunca ve el token de la tienda. */
( function () {
	var C = window.PeyCoDi;
	if ( ! C ) {
		return;
	}
	var box = document.getElementById( 'pey-codi-box' );
	var statusEl = document.getElementById( 'pey-codi-status' );
	var renewBtn = document.getElementById( 'pey-codi-renew' );
	var qrEl = document.getElementById( 'pey-codi-qr' );
	var expEl = document.getElementById( 'pey-codi-expires' );
	var samePhone = document.getElementById( 'pey-codi-same-phone' );
	var copyBtn = document.getElementById( 'pey-codi-copy' );
	var qrText = document.getElementById( 'pey-codi-qr-text' );
	var delay = 4000;
	var stopped = false;
	var countdown = null;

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

	function stopCountdown() {
		if ( countdown ) {
			clearInterval( countdown );
			countdown = null;
		}
	}

	// Cuenta regresiva (segundos que calculó el servidor: no depende del reloj del teléfono).
	var left = box ? parseInt( box.getAttribute( 'data-left' ), 10 ) || 0 : 0;
	if ( expEl && left > 0 ) {
		var end = Date.now() + left * 1000;
		var paint = function () {
			var s = Math.max( 0, Math.round( ( end - Date.now() ) / 1000 ) );
			expEl.textContent = C.i18n.left.replace( '%s', Math.floor( s / 60 ) + ':' + ( '0' + ( s % 60 ) ).slice( -2 ) );
			if ( s === 0 ) {
				stopCountdown();
			}
		};
		paint();
		countdown = setInterval( paint, 1000 );
	}

	// En teléfonos (pantalla táctil) la ayuda para pagar desde el mismo cel aparece abierta.
	if ( samePhone && window.matchMedia && window.matchMedia( '(pointer: coarse)' ).matches ) {
		samePhone.open = true;
	}

	if ( copyBtn && qrText ) {
		copyBtn.addEventListener( 'click', function () {
			var done = function () {
				copyBtn.textContent = C.i18n.copied;
				setTimeout( function () {
					copyBtn.textContent = C.i18n.copy;
				}, 2000 );
			};
			if ( navigator.clipboard && window.isSecureContext ) {
				navigator.clipboard.writeText( qrText.value ).then( done, function () {
					qrText.select();
				} );
			} else {
				qrText.select();
				try {
					if ( document.execCommand( 'copy' ) ) {
						done();
					}
				} catch ( e ) {}
			}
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
				stopCountdown();
				if ( box ) {
					box.classList.add( 'is-paid' );
				}
				say( C.i18n.paid );
				setTimeout( function () {
					window.location.assign( C.redirect );
				}, 1200 );
			} else if ( s === 'review' ) {
				stopped = true;
				stopCountdown();
				say( C.i18n.review );
			} else if ( s === 'expired' ) {
				stopped = true;
				stopCountdown();
				if ( box ) {
					box.classList.add( 'is-expired' );
				}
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
