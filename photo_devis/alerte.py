"""Alerte quand Gmail refuse l'identifiant (mot de passe d'application révoqué)."""

import json
import time
import urllib.request

from .config import log

SEUIL = 3  # refus consécutifs avant d'alerter
RAPPEL = 24 * 3600  # un rappel par jour tant que ce n'est pas réparé


def envoyer(cfg, texte: str) -> bool:
    """POST JSON sur la première URL qui répond. Ne lève jamais : une alerte ne doit pas arrêter le service."""
    charge = {"text": texte}
    if cfg.alerte_canal:
        charge["chatId"] = cfg.alerte_canal
    for url in cfg.alerte_urls:
        try:
            req = urllib.request.Request(url, data=json.dumps(charge).encode(), headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=15):
                return True
        except Exception as e:
            log(f"[ALERTE] echec d'envoi: {e}")
    return False


class SuiviAuth:
    """Compte les refus d'identifiant ; l'heure de la dernière alerte est persistée pour survivre au redémarrage."""

    def __init__(self, cfg, etat):
        self.cfg = cfg
        self.etat = etat
        self.refus = 0

    def refusee(self) -> None:
        self.refus += 1
        if not self.cfg.alerte_urls or self.refus < SEUIL:
            return
        if time.time() - self.etat.lire_alerte_auth() < RAPPEL:
            return
        texte = (
            "🔑 **photo-devis : Gmail refuse le mot de passe**\n\n"
            f"Compte `{self.cfg.gmail_address}` : {self.refus} refus de suite. "
            "Les demandes de devis ne sont plus traitées.\n"
            "Cause probable : mot de passe Google changé, ce qui révoque les mots de passe d'application.\n"
            f"1. Nouveau mot de passe : <https://myaccount.google.com/apppasswords?authuser={self.cfg.gmail_address}>\n"
            "2. Mettre à jour GMAIL_APP_PASSWORD dans le .env, puis redémarrer le service"
        )
        if envoyer(self.cfg, texte):
            self.etat.ecrire_alerte_auth(time.time())

    def acceptee(self) -> None:
        self.refus = 0
        if self.etat.lire_alerte_auth() and envoyer(
            self.cfg, "✅ **photo-devis : connexion Gmail rétablie**, les demandes de devis sont de nouveau traitées."
        ):
            self.etat.effacer_alerte_auth()
