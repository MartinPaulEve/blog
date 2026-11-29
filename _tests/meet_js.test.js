/* Behavioural tests for the /meet page's invitation handling (run from
 * the blog root; the host has no node of its own, so borrow one):
 *
 *     nix shell nixpkgs#nodejs --command node --test _tests/meet_js.test.js
 */
'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const meet = require('../assets/js/meet.js');

const CODE = 'k7x2m9qd4tpw';

/* A fetch that must not be used: resolving this invitation needs no server. */
function noFetch() {
    throw new Error('fetch was called');
}

/* A fetch that answers every request with the given response, and
   remembers what was asked for. */
function fetchReturning(response) {
    const asked = [];
    const fn = function (url) {
        asked.push(url);
        return Promise.resolve(response);
    };
    fn.asked = asked;
    return fn;
}

function ok(body) {
    return { ok: true, status: 200, json: () => Promise.resolve(body) };
}

test('a bare code in the fragment is read as a short invitation', () => {
    const invite = meet.parseInvite('#' + CODE);
    assert.equal(invite.code, CODE);
    assert.equal(invite.room, null);
    assert.equal(invite.jwt, null);
});

test('a short code survives being upper-cased or padded in transit', () => {
    assert.equal(meet.parseInvite('#' + CODE.toUpperCase()).code, CODE);
    assert.equal(meet.parseInvite('#' + CODE + '%20').code, CODE);
});

test('a long guest link still yields its room and token, and no code', () => {
    const invite = meet.parseInvite('#room=family-call&jwt=TOKEN');
    assert.equal(invite.room, 'family-call');
    assert.equal(invite.jwt, 'TOKEN');
    assert.equal(invite.code, null);
});

test('a host link can name the short code to share', () => {
    const invite = meet.parseInvite('#room=family-call&jwt=TOKEN&code=' + CODE);
    assert.equal(invite.room, 'family-call');
    assert.equal(invite.jwt, 'TOKEN');
    assert.equal(invite.code, CODE);
    assert.equal(invite.guest, null);
});

test('an older host link carrying the guest token still parses', () => {
    const invite = meet.parseInvite('#room=family-call&jwt=TOKEN&guest=GUEST');
    assert.equal(invite.guest, 'GUEST');
    assert.equal(invite.code, null);
});

test('a room that happens to look like a code is still a room', () => {
    const invite = meet.parseInvite('#room=' + CODE + '&jwt=TOKEN');
    assert.equal(invite.room, CODE);
    assert.equal(invite.code, null);
});

test('a code parameter that is not a code is dropped', () => {
    assert.equal(meet.parseInvite('#room=family-call&jwt=TOKEN&code=nope').code, null);
    assert.equal(meet.parseInvite('#room=family-call&jwt=TOKEN&code=../../x').code, null);
});

test('a fragment that is neither a room nor a code invites nobody', () => {
    for (const hash of ['', '#', '#hello', '#k7x2m9qd4tp', '#k7x2m9qd4tpwx', '#i7x2m9qd4tpw']) {
        const invite = meet.parseInvite(hash);
        assert.equal(invite.room, null, hash);
        assert.equal(invite.code, null, hash);
    }
});

test('the token for a code lives under /meet/t/', () => {
    assert.equal(meet.tokenUrl(CODE), '/meet/t/' + CODE + '.json');
});

test('a short link is the page address plus the code', () => {
    assert.equal(meet.shortLink('https://eve.gd', '/meet/', CODE), 'https://eve.gd/meet/#' + CODE);
});

test('a well-formed drop gives up its room and token', () => {
    assert.deepEqual(meet.parseDrop({ room: 'family-call', jwt: 'TOKEN' }),
        { room: 'family-call', jwt: 'TOKEN' });
});

test('a drop with a bad room or no token is not an invitation', () => {
    const bad = [
        null, undefined, 'text', 42, [],
        {},
        { room: 'family-call' },
        { room: 'family-call', jwt: '' },
        { room: 'family-call', jwt: 7 },
        { jwt: 'TOKEN' },
        { room: 'no', jwt: 'TOKEN' },
        { room: 'has space', jwt: 'TOKEN' },
        { room: '../etc', jwt: 'TOKEN' }
    ];
    for (const data of bad) {
        assert.equal(meet.parseDrop(data), null, JSON.stringify(data));
    }
});

test('a long link resolves to itself without asking the server', async () => {
    const invite = meet.parseInvite('#room=family-call&jwt=TOKEN&name=Ada');
    const resolved = await meet.resolveInvite(invite, noFetch);
    assert.equal(resolved.room, 'family-call');
    assert.equal(resolved.jwt, 'TOKEN');
    assert.equal(resolved.name, 'Ada');
});

test('a host link naming a code resolves without asking the server', async () => {
    const invite = meet.parseInvite('#room=family-call&jwt=TOKEN&code=' + CODE);
    const resolved = await meet.resolveInvite(invite, noFetch);
    assert.equal(resolved.room, 'family-call');
    assert.equal(resolved.jwt, 'TOKEN');
    assert.equal(resolved.code, CODE);
});

test('no invitation at all resolves to no room without asking the server', async () => {
    const resolved = await meet.resolveInvite(meet.parseInvite(''), noFetch);
    assert.equal(resolved.room, null);
});

test('a short code is swapped for the room and token on the server', async () => {
    const fetchFn = fetchReturning(ok({ room: 'family-call', jwt: 'TOKEN' }));
    const resolved = await meet.resolveInvite(meet.parseInvite('#' + CODE), fetchFn);
    assert.equal(resolved.room, 'family-call');
    assert.equal(resolved.jwt, 'TOKEN');
    assert.equal(resolved.code, CODE);
    assert.deepEqual(fetchFn.asked, ['/meet/t/' + CODE + '.json']);
});

test('a code the server no longer holds is no invitation', async () => {
    const fetchFn = fetchReturning({ ok: false, status: 404, json: () => Promise.resolve({}) });
    assert.equal(await meet.resolveInvite(meet.parseInvite('#' + CODE), fetchFn), null);
});

test('a server that cannot be reached is no invitation', async () => {
    const fetchFn = () => Promise.reject(new TypeError('network down'));
    assert.equal(await meet.resolveInvite(meet.parseInvite('#' + CODE), fetchFn), null);
});

test('a browser with no fetch is no invitation rather than a crash', async () => {
    assert.equal(await meet.resolveInvite(meet.parseInvite('#' + CODE), undefined), null);
});

test('a drop that is not JSON is no invitation', async () => {
    const fetchFn = fetchReturning({
        ok: true, status: 200, json: () => Promise.reject(new SyntaxError('bad json'))
    });
    assert.equal(await meet.resolveInvite(meet.parseInvite('#' + CODE), fetchFn), null);
});

test('a drop holding a bad room is no invitation', async () => {
    const fetchFn = fetchReturning(ok({ room: '../etc', jwt: 'TOKEN' }));
    assert.equal(await meet.resolveInvite(meet.parseInvite('#' + CODE), fetchFn), null);
});
