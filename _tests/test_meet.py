"""Behavioural tests for the /meet link minter (run from the blog root):

    uv run --with pyyaml --with pyjwt --with cryptography --with pytest -m pytest _tests/test_meet.py
"""

import datetime
import io
import json
import os
import pathlib
import re
import subprocess
import sys

import jwt as pyjwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "_meet"))

import meet

APP_ID = "vpaas-magic-cookie-0123456789abcdef0123456789abcdef"
KEY_ID = "abc123"
NOW = datetime.datetime(2026, 11, 4, 12, 0, tzinfo=datetime.UTC)
ROOM_RE = re.compile(r"^[a-z0-9_-]{6,64}$")
# Twelve characters of lowercase Crockford base32: no i, l, o or u.
CODE_RE = re.compile(r"^[0-9a-hjkmnp-tv-z]{12}$")
CODE = "k7x2m9qd4tpw"


class FakeSsh:
    """Stands in for subprocess.run: records what would cross the wire."""

    def __init__(self, returncode=0, raises=None):
        self.returncode = returncode
        self.raises = raises
        self.payloads = []

    def __call__(self, cmd, **kwargs):
        payload = kwargs.get("input")
        if isinstance(payload, bytes):
            payload = payload.decode("utf-8")
        self.payloads.append(payload)
        if self.raises:
            raise self.raises
        return subprocess.CompletedProcess(cmd, self.returncode, b"", b"")


class Uploader:
    """Stands in for upload_guest_token: records each drop it is asked for."""

    def __init__(self, succeeds=True):
        self.succeeds = succeeds
        self.drops = []

    def __call__(self, code, room, guest_jwt):
        self.drops.append({"code": code, "room": room, "jwt": guest_jwt})
        return self.succeeds


@pytest.fixture(scope="module")
def keypair():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    public_pem = key.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return private_pem, public_pem


class TestRandomRoom:
    def test_is_a_valid_lowercase_room_name(self):
        room = meet.random_room()
        assert ROOM_RE.match(room)
        assert room == room.lower()

    def test_is_long_enough_to_be_a_secret(self):
        assert len(meet.random_room()) >= 16

    def test_two_rooms_differ(self):
        assert meet.random_room() != meet.random_room()


class TestRandomCode:
    def test_is_twelve_characters_with_no_lookalikes(self):
        assert CODE_RE.match(meet.random_code())

    def test_two_codes_differ(self):
        assert meet.random_code() != meet.random_code()


class TestUploadGuestToken:
    def test_reports_success_when_the_server_accepts_the_drop(self):
        assert meet.upload_guest_token(CODE, "room-one", "GUEST", run=FakeSsh(0)) is True

    def test_sends_the_room_and_guest_token_as_json(self):
        ssh = FakeSsh(0)
        meet.upload_guest_token(CODE, "room-one", "GUEST", run=ssh)
        assert [json.loads(p) for p in ssh.payloads] == [{"room": "room-one", "jwt": "GUEST"}]

    def test_reports_failure_when_the_server_refuses(self):
        assert meet.upload_guest_token(CODE, "room-one", "GUEST", run=FakeSsh(1)) is False

    def test_reports_failure_when_the_connection_hangs(self):
        ssh = FakeSsh(raises=subprocess.TimeoutExpired(cmd="ssh", timeout=20))
        assert meet.upload_guest_token(CODE, "room-one", "GUEST", run=ssh) is False

    def test_reports_failure_when_ssh_cannot_be_run(self):
        ssh = FakeSsh(raises=FileNotFoundError("ssh"))
        assert meet.upload_guest_token(CODE, "room-one", "GUEST", run=ssh) is False

    @pytest.mark.parametrize("bad", ["", "short", "K7X2M9QD4TPW", "k7x2m9qd4tp;", "../../etc/pwd", "k7x2m9qd4tpw; rm"])
    def test_refuses_anything_that_is_not_a_code(self, bad):
        ssh = FakeSsh(0)
        with pytest.raises(ValueError):
            meet.upload_guest_token(bad, "room-one", "GUEST", run=ssh)
        assert ssh.payloads == []


class TestDropOnServer:
    """What the server ends up holding. The script meant for the far end
    of the SSH call runs in a local shell against a throwaway directory."""

    @pytest.fixture
    def drop_dir(self, tmp_path, monkeypatch):
        target = tmp_path / "site" / "meet" / "t"
        monkeypatch.setattr(meet, "DROP_DIR", str(target))
        return target

    @staticmethod
    def local_shell(cmd, **kwargs):
        kwargs.pop("check", None)
        return subprocess.run(["sh", "-c", cmd[-1]], check=False, **kwargs)

    def drop(self, code=CODE):
        return meet.upload_guest_token(code, "room-one", "GUEST", run=self.local_shell)

    def age(self, path, hours):
        then = datetime.datetime.now().timestamp() - hours * 3600
        os.utime(path, (then, then))

    def test_the_token_file_lands_under_its_code(self, drop_dir):
        assert self.drop() is True
        assert json.loads((drop_dir / f"{CODE}.json").read_text()) == {"room": "room-one", "jwt": "GUEST"}

    def test_the_web_server_can_read_the_token_file(self, drop_dir):
        self.drop()
        assert (drop_dir / f"{CODE}.json").stat().st_mode & 0o044 == 0o044

    def test_the_directory_cannot_be_listed(self, drop_dir):
        self.drop()
        assert (drop_dir / "index.html").read_text() == ""

    def test_nothing_but_the_token_and_the_index_is_left_behind(self, drop_dir):
        self.drop()
        assert sorted(p.name for p in drop_dir.iterdir()) == sorted([f"{CODE}.json", "index.html"])

    def test_expired_tokens_are_pruned(self, drop_dir):
        self.drop("0000000000aa")
        self.age(drop_dir / "0000000000aa.json", hours=25)
        self.drop()
        assert not (drop_dir / "0000000000aa.json").exists()

    def test_tokens_that_may_still_be_live_are_kept(self, drop_dir):
        self.drop("0000000000aa")
        self.age(drop_dir / "0000000000aa.json", hours=23)
        self.drop()
        assert (drop_dir / "0000000000aa.json").exists()

    def test_pruning_spares_the_index(self, drop_dir):
        self.drop()
        self.age(drop_dir / "index.html", hours=72)
        self.drop("0000000000aa")
        assert (drop_dir / "index.html").exists()


class TestValidateRoom:
    def test_accepts_a_plain_name_and_lowercases_it(self):
        assert meet.validate_room("Family-Call") == "family-call"

    def test_strips_surrounding_whitespace(self):
        assert meet.validate_room("  weekly_call ") == "weekly_call"

    @pytest.mark.parametrize("bad", ["", "abc", "has space", "slash/room", "a" * 65, "*"])
    def test_rejects_names_that_would_not_survive_a_url(self, bad):
        with pytest.raises(ValueError):
            meet.validate_room(bad)


class TestBuildClaims:
    def claims(self, **kw):
        args = {"app_id": APP_ID, "room": "room-one", "host_name": "Martin", "now": NOW, "hours": 2}
        args.update(kw)
        return meet.build_claims(**args)

    def test_fixed_jaas_claims(self):
        c = self.claims()
        assert c["aud"] == "jitsi"
        assert c["iss"] == "chat"
        assert c["sub"] == APP_ID

    def test_room_is_the_specific_room_never_a_wildcard(self):
        assert self.claims()["room"] == "room-one"

    def test_host_is_moderator_with_display_name(self):
        user = self.claims()["context"]["user"]
        assert user["moderator"] == "true"
        assert user["name"] == "Martin"
        assert user["id"]

    def test_email_is_included_only_when_given(self):
        assert "email" not in self.claims()["context"]["user"]
        assert self.claims(email="m@example.org")["context"]["user"]["email"] == "m@example.org"

    def test_lifetime_matches_requested_hours(self):
        c = self.claims(hours=3)
        assert c["exp"] - c["nbf"] == pytest.approx(3 * 3600, abs=120)
        assert c["nbf"] <= int(NOW.timestamp())
        assert c["exp"] > int(NOW.timestamp())

    def test_hours_are_clamped_to_the_maximum(self):
        c = self.claims(hours=1000)
        assert c["exp"] - c["nbf"] <= meet.MAX_HOURS * 3600 + 120

    def test_guest_claims_are_not_moderator_and_carry_no_identity(self):
        c = self.claims(moderator=False)
        user = c["context"]["user"]
        assert user["moderator"] == "false"
        assert "name" not in user
        assert "id" not in user
        assert "email" not in user
        assert c["room"] == "room-one"

    def test_premium_features_are_off(self):
        features = self.claims()["context"]["features"]
        assert features
        assert all(v == "false" for v in features.values())


class TestSign:
    def test_token_verifies_with_the_public_key(self, keypair):
        private_pem, public_pem = keypair
        claims = meet.build_claims(APP_ID, "room-one", "Martin", NOW, 2)
        token = meet.sign(claims, private_pem, APP_ID, KEY_ID)
        decoded = pyjwt.decode(
            token, public_pem, algorithms=["RS256"], audience="jitsi",
            options={"verify_exp": False, "verify_nbf": False},
        )
        assert decoded["room"] == "room-one"
        assert decoded["context"]["user"]["moderator"] == "true"

    def test_header_names_the_key(self, keypair):
        private_pem, _ = keypair
        claims = meet.build_claims(APP_ID, "room-one", "Martin", NOW, 2)
        header = pyjwt.get_unverified_header(meet.sign(claims, private_pem, APP_ID, KEY_ID))
        assert header["alg"] == "RS256"
        assert header["kid"] == f"{APP_ID}/{KEY_ID}"
        assert header["typ"] == "JWT"

    def test_key_id_already_prefixed_with_the_app_id_is_not_doubled(self, keypair):
        private_pem, _ = keypair
        claims = meet.build_claims(APP_ID, "room-one", "Martin", NOW, 2)
        header = pyjwt.get_unverified_header(meet.sign(claims, private_pem, APP_ID, f"{APP_ID}/{KEY_ID}"))
        assert header["kid"] == f"{APP_ID}/{KEY_ID}"

    def test_kid_for_a_key_id_is_exposed_for_diagnostics(self):
        assert meet.kid_for(APP_ID, KEY_ID) == f"{APP_ID}/{KEY_ID}"
        assert meet.kid_for(APP_ID, f"{APP_ID}/{KEY_ID}") == f"{APP_ID}/{KEY_ID}"

    def test_token_from_the_wrong_key_does_not_verify(self, keypair):
        private_pem, _ = keypair
        other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        other_pub = other.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
        )
        claims = meet.build_claims(APP_ID, "room-one", "Martin", NOW, 2)
        token = meet.sign(claims, private_pem, APP_ID, KEY_ID)
        with pytest.raises(pyjwt.InvalidSignatureError):
            pyjwt.decode(token, other_pub, algorithms=["RS256"], audience="jitsi",
                         options={"verify_exp": False})


class TestBuildLinks:
    def test_guest_link_carries_the_room_and_guest_token_in_the_fragment(self):
        links = meet.build_links("https://eve.gd", "room-one", host_jwt="HOST", guest_jwt="GUEST")
        assert links["guest"] == "https://eve.gd/meet/#room=room-one&jwt=GUEST"

    def test_host_link_carries_the_host_token_and_the_guest_token_to_share(self):
        links = meet.build_links("https://eve.gd", "room-one", host_jwt="HOST", guest_jwt="GUEST")
        assert links["host"] == "https://eve.gd/meet/#room=room-one&jwt=HOST&guest=GUEST"

    def test_host_link_without_a_guest_token_has_no_guest_parameter(self):
        links = meet.build_links("https://eve.gd", "room-one", host_jwt="HOST")
        assert links["host"] == "https://eve.gd/meet/#room=room-one&jwt=HOST"

    def test_links_without_tokens_carry_only_the_room(self):
        links = meet.build_links("https://eve.gd", "room-one")
        assert links["guest"] == "https://eve.gd/meet/#room=room-one"
        assert links["host"] is None

    def test_nothing_goes_in_the_query_string(self):
        links = meet.build_links("https://eve.gd/", "room-one", host_jwt="HOST", guest_jwt="GUEST")
        assert "?" not in links["host"]
        assert "?" not in links["guest"]
        assert "//meet" not in links["guest"]


class TestBuildShortLinks:
    def test_guest_link_is_just_the_code(self):
        links = meet.build_links("https://eve.gd", "room-one", host_jwt="HOST", guest_jwt="GUEST", code=CODE)
        assert links["guest"] == f"https://eve.gd/meet/#{CODE}"

    def test_host_link_carries_the_code_instead_of_the_guest_token(self):
        links = meet.build_links("https://eve.gd", "room-one", host_jwt="HOST", guest_jwt="GUEST", code=CODE)
        assert links["host"] == f"https://eve.gd/meet/#room=room-one&jwt=HOST&code={CODE}"

    def test_guest_only_short_link_has_no_host_link(self):
        links = meet.build_links("https://eve.gd", "room-one", guest_jwt="GUEST", code=CODE)
        assert links == {"guest": f"https://eve.gd/meet/#{CODE}", "host": None}


class TestLoadConfig:
    def write_data(self, tmp_path, **overrides):
        data = {"app_id": APP_ID, "key_id": KEY_ID, "host_name": "Martin"}
        data.update(overrides)
        path = tmp_path / "meet.yml"
        path.write_text("\n".join(f"{k}: {v}" for k, v in data.items()), encoding="utf-8")
        return path

    def test_reads_tenant_settings_and_private_key(self, tmp_path, keypair):
        private_pem, _ = keypair
        key_file = tmp_path / "jaas.pem"
        key_file.write_bytes(private_pem)
        cfg = meet.load_config(self.write_data(tmp_path), {"JAAS_PRIVATE_KEY_FILE": str(key_file)})
        assert cfg["app_id"] == APP_ID
        assert cfg["key_id"] == KEY_ID
        assert cfg["host_name"] == "Martin"
        assert cfg["private_key_pem"] == private_pem

    def test_missing_key_setting_is_a_clear_error(self, tmp_path):
        with pytest.raises(meet.ConfigError, match="JAAS_PRIVATE_KEY_FILE"):
            meet.load_config(self.write_data(tmp_path), {})

    def test_missing_key_file_is_a_clear_error(self, tmp_path):
        with pytest.raises(meet.ConfigError, match="jaas.pem"):
            meet.load_config(self.write_data(tmp_path), {"JAAS_PRIVATE_KEY_FILE": str(tmp_path / "jaas.pem")})

    def test_key_file_that_is_not_a_pem_private_key_is_a_clear_error(self, tmp_path):
        key_file = tmp_path / "jaas.pk"
        key_file.write_text("this is not a key", encoding="utf-8")
        with pytest.raises(meet.ConfigError, match="PEM"):
            meet.load_config(self.write_data(tmp_path), {"JAAS_PRIVATE_KEY_FILE": str(key_file)})

    def test_pk_extension_is_fine_when_the_contents_are_pem(self, tmp_path, keypair):
        private_pem, _ = keypair
        key_file = tmp_path / "jaas.pk"
        key_file.write_bytes(private_pem)
        cfg = meet.load_config(self.write_data(tmp_path), {"JAAS_PRIVATE_KEY_FILE": str(key_file)})
        assert cfg["private_key_pem"] == private_pem

    def test_placeholder_key_id_is_a_clear_error(self, tmp_path, keypair):
        private_pem, _ = keypair
        key_file = tmp_path / "jaas.pem"
        key_file.write_bytes(private_pem)
        data = self.write_data(tmp_path, key_id="REPLACE_WITH_KEY_ID")
        with pytest.raises(meet.ConfigError, match="key_id"):
            meet.load_config(data, {"JAAS_PRIVATE_KEY_FILE": str(key_file)})


class CliHarness:
    """Shared set-up for the CLI tests: a throwaway key, config and runner."""

    @pytest.fixture
    def env(self, tmp_path, keypair, monkeypatch):
        private_pem, public_pem = keypair
        key_file = tmp_path / "jaas.pem"
        key_file.write_bytes(private_pem)
        data = tmp_path / "meet.yml"
        data.write_text(f"app_id: {APP_ID}\nkey_id: {KEY_ID}\nhost_name: Martin\n", encoding="utf-8")
        monkeypatch.setattr(meet, "DATA_FILE", str(data))
        monkeypatch.setattr(meet, "copy_to_clipboard", lambda text: False)
        return {"JAAS_PRIVATE_KEY_FILE": str(key_file), "_public_pem": public_pem}

    def run(self, argv, env, upload=None):
        """Run the CLI. Unless a test says otherwise the drop fails, so the
        network is never touched and the long links are what comes out."""
        out = io.StringIO()
        upload = Uploader(succeeds=False) if upload is None else upload
        code = meet.main(argv, env={k: v for k, v in env.items() if not k.startswith("_")},
                         out=out, upload=upload)
        return code, out.getvalue()

    def decode(self, token, env):
        return pyjwt.decode(token, env["_public_pem"], algorithms=["RS256"], audience="jitsi")

    def tokens(self, text, room):
        return re.findall(r"https://eve\.gd/meet/#room=" + room + r"&jwt=([^&\s]+)", text)


class TestCli(CliHarness):

    def test_new_prints_a_moderator_host_link_and_a_guest_link(self, env):
        code, text = self.run(["new", "--room", "family-call", "--hours", "2"], env)
        assert code == 0
        tokens = self.tokens(text, "family-call")
        assert len(tokens) == 2
        roles = {}
        for token in tokens:
            decoded = pyjwt.decode(token, env["_public_pem"], algorithms=["RS256"], audience="jitsi")
            assert decoded["room"] == "family-call"
            roles[decoded["context"]["user"]["moderator"]] = decoded
        assert set(roles) == {"true", "false"}
        assert roles["true"]["context"]["user"]["name"] == "Martin"

    def test_new_reports_the_kid_it_signed_with(self, env):
        _, text = self.run(["new", "--room", "family-call"], env)
        assert f"{APP_ID}/{KEY_ID}" in text

    def test_new_without_room_mints_a_random_one(self, env):
        code, text = self.run(["new"], env)
        assert code == 0
        rooms = set(re.findall(r"#room=([a-z0-9_-]+)", text))
        assert len(rooms) == 1
        assert ROOM_RE.match(rooms.pop())

    def test_guest_link_mints_a_fresh_non_moderator_token(self, env):
        code, text = self.run(["guest-link", "family-call"], env)
        assert code == 0
        tokens = self.tokens(text, "family-call")
        assert len(tokens) == 1
        decoded = pyjwt.decode(tokens[0], env["_public_pem"], algorithms=["RS256"], audience="jitsi")
        assert decoded["context"]["user"]["moderator"] == "false"

    def test_bad_room_name_fails_cleanly(self, env):
        code, _ = self.run(["new", "--room", "has space"], env)
        assert code != 0


class TestCliShortLinks(CliHarness):
    """The CLI once the guest token can be dropped on the server."""

    def test_new_prints_a_short_guest_link(self, env):
        upload = Uploader()
        code, text = self.run(["new", "--room", "family-call"], env, upload)
        assert code == 0
        [drop] = upload.drops
        assert CODE_RE.match(drop["code"])
        assert f"  https://eve.gd/meet/#{drop['code']}\n" in text

    def test_new_drops_a_guest_token_for_the_room(self, env):
        upload = Uploader()
        self.run(["new", "--room", "family-call"], env, upload)
        [drop] = upload.drops
        assert drop["room"] == "family-call"
        decoded = self.decode(drop["jwt"], env)
        assert decoded["room"] == "family-call"
        assert decoded["context"]["user"]["moderator"] == "false"

    def test_new_host_link_carries_the_code_not_the_guest_token(self, env):
        upload = Uploader()
        _, text = self.run(["new", "--room", "family-call"], env, upload)
        [drop] = upload.drops
        [host] = re.findall(r"https://eve\.gd/meet/#room=family-call&jwt=\S+", text)
        assert host.endswith(f"&code={drop['code']}")
        assert "&guest=" not in host
        token = re.match(r".*&jwt=([^&]+)&code=", host).group(1)
        assert self.decode(token, env)["context"]["user"]["moderator"] == "true"

    def test_new_never_uploads_the_moderator_token(self, env):
        upload = Uploader()
        _, text = self.run(["new", "--room", "family-call"], env, upload)
        [host_token] = re.findall(r"#room=family-call&jwt=([^&\s]+)", text)
        assert all(host_token not in str(value) for drop in upload.drops for value in drop.values())

    def test_new_copies_the_short_link(self, env, monkeypatch):
        copied = []
        monkeypatch.setattr(meet, "copy_to_clipboard", lambda text: copied.append(text) or True)
        upload = Uploader()
        self.run(["new", "--room", "family-call"], env, upload)
        assert copied == [f"https://eve.gd/meet/#{upload.drops[0]['code']}"]

    def test_new_falls_back_to_long_links_when_the_drop_fails(self, env, capsys):
        code, text = self.run(["new", "--room", "family-call"], env, Uploader(succeeds=False))
        assert code == 0
        assert len(self.tokens(text, "family-call")) == 2
        assert "&guest=" in text
        assert "&code=" not in text
        assert "long" in capsys.readouterr().err.lower()

    def test_new_long_uploads_nothing(self, env):
        upload = Uploader()
        code, text = self.run(["new", "--room", "family-call", "--long"], env, upload)
        assert code == 0
        assert upload.drops == []
        assert len(self.tokens(text, "family-call")) == 2

    def test_each_mint_for_a_stable_room_gets_a_fresh_code(self, env):
        upload = Uploader()
        self.run(["new", "--room", "family-call"], env, upload)
        self.run(["new", "--room", "family-call"], env, upload)
        first, second = (drop["code"] for drop in upload.drops)
        assert first != second

    def test_guest_link_prints_a_short_link(self, env):
        upload = Uploader()
        code, text = self.run(["guest-link", "family-call"], env, upload)
        assert code == 0
        [drop] = upload.drops
        assert f"  https://eve.gd/meet/#{drop['code']}\n" in text
        assert self.decode(drop["jwt"], env)["context"]["user"]["moderator"] == "false"

    def test_guest_link_falls_back_to_a_long_link_when_the_drop_fails(self, env):
        code, text = self.run(["guest-link", "family-call"], env, Uploader(succeeds=False))
        assert code == 0
        [token] = self.tokens(text, "family-call")
        assert self.decode(token, env)["room"] == "family-call"

    def test_guest_link_long_uploads_nothing(self, env):
        upload = Uploader()
        _, text = self.run(["guest-link", "family-call", "--long"], env, upload)
        assert upload.drops == []
        assert len(self.tokens(text, "family-call")) == 1


class TestCopyToClipboard:
    def test_returns_false_when_no_clipboard_tool_exists(self, monkeypatch):
        monkeypatch.setattr(meet.shutil, "which", lambda name: None)
        assert meet.copy_to_clipboard("hello") is False

    def test_does_not_hang_a_caller_reading_its_output(self, tmp_path):
        """wl-copy forks a child that keeps serving the clipboard; if that
        child inherits our stdout, anything piping meet.py's output waits
        forever. Run the helper with a fake wl-copy that does the same and
        require it to finish promptly with its stdout captured."""
        fake = tmp_path / "wl-copy"
        fake.write_text("#!/bin/sh\ncat >/dev/null\n(sleep 30) &\nexit 0\n")
        fake.chmod(0o755)
        env = dict(os.environ, PATH=f"{tmp_path}:{os.environ.get('PATH', '')}")
        here = str(pathlib.Path(meet.__file__).parent)
        code = (
            f"import sys; sys.path.insert(0, {here!r}); import meet; "
            "print('copied' if meet.copy_to_clipboard('hello') else 'not copied')"
        )
        result = subprocess.run(
            [sys.executable, "-c", code], check=False, env=env,
            capture_output=True, text=True, timeout=10,
        )
        assert result.stdout.strip() == "copied"
