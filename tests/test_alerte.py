import imaplib
import time

import pytest

from photo_devis import alerte, main
from photo_devis.config import Config
from photo_devis.state import Etat

REFUS = imaplib.IMAP4.error(b"[AUTHENTICATIONFAILED] Invalid credentials (Failure)")


class ImapVide:
    def uid(self, *a):
        return "OK", [b""]

    def logout(self):
        pass


@pytest.fixture
def banc(cfg, monkeypatch):
    """Boucle de polling avec IMAP simulé ; renvoie (jouer, messages envoyés, état)."""
    cfg.alerte_urls = ["http://alerte.test"]
    etat, envois = Etat(cfg.state_dir), []
    monkeypatch.setattr(alerte, "envoyer", lambda c, texte: envois.append(texte) or True)
    suivi = alerte.SuiviAuth(cfg, etat)

    def jouer(resultat, n=1):
        def connecter(_cfg):
            if isinstance(resultat, Exception):
                raise resultat
            return resultat

        monkeypatch.setattr(main.mail, "connecter_imap", connecter)
        for _ in range(n):
            main.poll(cfg, etat, suivi)

    return jouer, envois, etat


def test_alerte_au_troisieme_refus_une_seule_fois(banc):
    jouer, envois, _ = banc
    jouer(REFUS, 2)
    assert envois == []
    jouer(REFUS, 20)
    assert len(envois) == 1 and "refuse le mot de passe" in envois[0]


def test_coupure_reseau_n_alerte_pas(banc):
    jouer, envois, _ = banc
    jouer(TimeoutError("The read operation timed out"), 20)
    assert envois == []


def test_connexion_reussie_remet_le_compteur_a_zero(banc):
    jouer, envois, _ = banc
    jouer(REFUS, 2)
    jouer(ImapVide())
    jouer(REFUS, 2)
    assert envois == []


def test_rappel_apres_24h_puis_retablissement(banc):
    jouer, envois, etat = banc
    jouer(REFUS, 3)
    etat.ecrire_alerte_auth(time.time() - alerte.RAPPEL - 1)
    jouer(REFUS)
    assert len(envois) == 2
    jouer(ImapVide(), 3)
    assert len(envois) == 3 and "rétablie" in envois[2]
    assert etat.lire_alerte_auth() == 0


def test_config_alerte():
    base = {"GMAIL_ADDRESS": "a@x", "GMAIL_APP_PASSWORD": "x", "ANTHROPIC_API_KEY": "c"}
    assert Config.depuis_env(base).alerte_urls == []
    cfg = Config.depuis_env(dict(base, ALERTE_URLS="http://a, http://b", ALERTE_CANAL="42"))
    assert cfg.alerte_urls == ["http://a", "http://b"] and cfg.alerte_canal == "42"
