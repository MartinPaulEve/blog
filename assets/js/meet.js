/* /meet — private Jitsi (8x8 JaaS) calls from a static page.
 *
 * Everything that matters arrives in the URL fragment, which browsers
 * never send to the server. A host link carries `room` (the random room
 * name) and `jwt`, a moderator token signed locally by ./meet.sh. A guest
 * link is normally just a short code: ./meet.sh has already dropped the
 * guest's token on this server as /meet/t/<code>.json, and the page swaps
 * the code for it (the tenant refuses unauthenticated joins, so guests
 * need a token too). A long guest link carrying `room` and `jwt` itself
 * works as well. Without a usable invitation nothing from 8x8 is loaded
 * at all. With one, the JaaS loader is injected and the call fills the
 * frame; a moderator additionally gets a bar showing the guest link to
 * share.
 */
(function () {
    'use strict';

    var ROOM_RE = /^[a-z0-9_-]{6,64}$/;
    /* Twelve characters of lowercase Crockford base32, as ./meet.sh mints. */
    var CODE_RE = /^[0-9a-hjkmnp-tv-z]{12}$/;
    var DROP_PATH = '/meet/t/';
    var JAAS_DOMAIN = '8x8.vc';

    function asCode(text) {
        var code = (text || '').trim().toLowerCase();
        return CODE_RE.test(code) ? code : null;
    }

    function decoded(text) {
        try {
            return decodeURIComponent(text);
        } catch (e) {
            return text;
        }
    }

    /* Pure: read {room, jwt, guest, name, code} out of a fragment string.
       An invalid room comes back as null so callers need only one check.
       `code` is a short invitation code: the whole fragment on a guest
       link, or the `code` parameter a host link uses to name the guest
       link to share. */
    function parseInvite(hash) {
        var fragment = (hash || '').replace(/^#/, '');
        var params = new URLSearchParams(fragment);
        var room = (params.get('room') || '').trim().toLowerCase();
        return {
            room: ROOM_RE.test(room) ? room : null,
            jwt: params.get('jwt') || null,
            guest: params.get('guest') || null,
            name: (params.get('name') || '').trim() || null,
            code: asCode(decoded(fragment)) || asCode(params.get('code'))
        };
    }

    /* Pure: true when the token's payload claims moderator rights. This
       only decides whether to show the invite bar; 8x8 verifies the
       signature, not us. */
    function isModeratorToken(token) {
        try {
            var payload = token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/');
            var claims = JSON.parse(atob(payload));
            return !!(claims.context && claims.context.user &&
                String(claims.context.user.moderator) === 'true');
        } catch (e) {
            return false;
        }
    }

    /* Pure: where ./meet.sh dropped the guest token for a short code. */
    function tokenUrl(code) {
        return DROP_PATH + code + '.json';
    }

    /* Pure: read {room, jwt} out of a fetched drop, or null if it is not
       one. Nothing unchecked goes on to the call service. */
    function parseDrop(data) {
        if (!data || typeof data !== 'object') { return null; }
        if (typeof data.room !== 'string' || !ROOM_RE.test(data.room)) { return null; }
        if (typeof data.jwt !== 'string' || !data.jwt) { return null; }
        return { room: data.room, jwt: data.jwt };
    }

    /* Pure: the guest link for a short code. */
    function shortLink(origin, pathname, code) {
        return origin + pathname + '#' + code;
    }

    /* Turn a parsed invitation into one that can start a call. A link
       that already names its room is returned as it is; a bare short code
       is swapped for the room and token dropped on the server. Resolves
       to null when the code leads nowhere (expired and pruned, mistyped,
       server unreachable), never rejects. */
    function resolveInvite(invite, fetchFn) {
        if (invite.room || !invite.code) { return Promise.resolve(invite); }
        return Promise.resolve()
            .then(function () {
                return fetchFn(tokenUrl(invite.code), { cache: 'no-store' });
            })
            .then(function (response) {
                return response.ok ? response.json() : null;
            })
            .then(function (data) {
                var drop = parseDrop(data);
                if (!drop) { return null; }
                return {
                    room: drop.room,
                    jwt: drop.jwt,
                    guest: null,
                    name: invite.name,
                    code: invite.code
                };
            })
            .catch(function () { return null; });
    }

    function guestLink(room, guestToken) {
        return location.origin + location.pathname + '#room=' + room +
            '&jwt=' + guestToken;
    }

    function setStatus(title, text, link) {
        var box = document.getElementById('meet-status');
        box.innerHTML = '';
        var h = document.createElement('h1');
        h.textContent = title;
        var p = document.createElement('p');
        p.textContent = text;
        box.appendChild(h);
        box.appendChild(p);
        if (link) {
            var a = document.createElement('a');
            a.href = link.href;
            a.textContent = link.text;
            var p2 = document.createElement('p');
            p2.appendChild(a);
            box.appendChild(p2);
        }
        box.hidden = false;
    }

    function showInviteBar(link) {
        var bar = document.getElementById('meet-invite');
        var code = document.getElementById('meet-invite-link');
        var button = document.getElementById('meet-invite-copy');
        code.textContent = link;
        button.addEventListener('click', function () {
            var done = function () {
                button.textContent = 'Copied';
                setTimeout(function () { button.textContent = 'Copy'; }, 2000);
            };
            if (navigator.clipboard && navigator.clipboard.writeText) {
                navigator.clipboard.writeText(link).then(done, function () {
                    window.prompt('Copy the guest link:', link);
                });
            } else {
                window.prompt('Copy the guest link:', link);
            }
        });
        bar.hidden = false;
    }

    function loadJaas(appId, callback) {
        if (window.JitsiMeetExternalAPI) { callback(); return; }
        var script = document.createElement('script');
        script.src = 'https://' + JAAS_DOMAIN + '/' + appId + '/external_api.js';
        script.async = true;
        script.onload = callback;
        script.onerror = function () {
            setStatus('Could not load the call',
                'The video service did not respond. Reload the page to try again.');
        };
        document.head.appendChild(script);
    }

    function startCall(appId, invite) {
        var frame = document.getElementById('jaas-container');
        var status = document.getElementById('meet-status');
        var rejoin = location.href;

        status.hidden = true;
        frame.hidden = false;

        var options = {
            roomName: appId + '/' + invite.room,
            parentNode: frame,
            configOverwrite: {
                prejoinConfig: { enabled: true },
                startWithAudioMuted: false,
                disableDeepLinking: true
            },
            interfaceConfigOverwrite: {
                SHOW_JITSI_WATERMARK: false
            }
        };
        if (invite.jwt) { options.jwt = invite.jwt; }
        if (invite.name) { options.userInfo = { displayName: invite.name }; }

        var api = new window.JitsiMeetExternalAPI(JAAS_DOMAIN, options);

        /* The token is now inside the iframe; take it off the address bar
           so a screenshot or shared tab cannot leak it. The invite bar
           keeps the guest link to hand for the host. */
        if (invite.jwt && window.history && history.replaceState) {
            history.replaceState(null, '', location.pathname + '#room=' + invite.room);
        }

        api.addEventListener('readyToClose', function () {
            api.dispose();
            frame.hidden = true;
            frame.innerHTML = '';
            document.getElementById('meet-invite').hidden = true;
            setStatus('Call ended', 'You have left the call.',
                { href: rejoin, text: 'Rejoin the call' });
        });
    }

    function init() {
        var scriptTag = document.currentScript ||
            document.querySelector('script[src*="/assets/js/meet.js"]');
        var appId = scriptTag && scriptTag.getAttribute('data-app-id');
        var invite = parseInvite(location.hash);

        if (!appId) {
            setStatus('Call room not configured',
                'The video-call tenant is not set on this site yet.');
            return;
        }
        if (!invite.room && !invite.code) {
            /* Leave the page's own "you need an invitation" text showing
               and, crucially, load nothing from 8x8. */
            return;
        }
        resolveInvite(invite, window.fetch && window.fetch.bind(window)).then(function (resolved) {
            if (!resolved) {
                /* Still nothing loaded from 8x8. */
                setStatus('Invitation not valid',
                    'This invitation link has expired or is not valid. Ask for a new one.');
                return;
            }
            if (resolved.jwt && isModeratorToken(resolved.jwt)) {
                if (resolved.code) {
                    showInviteBar(shortLink(location.origin, location.pathname, resolved.code));
                } else if (resolved.guest) {
                    showInviteBar(guestLink(resolved.room, resolved.guest));
                }
            }
            loadJaas(appId, function () { startCall(appId, resolved); });
        });
    }

    /* Under a test runner there is no page: hand over the pure parts and
       start nothing. */
    if (typeof module !== 'undefined' && module.exports) {
        module.exports = {
            parseInvite: parseInvite,
            isModeratorToken: isModeratorToken,
            tokenUrl: tokenUrl,
            parseDrop: parseDrop,
            shortLink: shortLink,
            resolveInvite: resolveInvite
        };
        return;
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
}());
