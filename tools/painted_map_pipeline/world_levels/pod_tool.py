"""One shape for the tools the studio installs on a pod (PLAN_studio_cleanup.md, item 14): HYPIR
(``pod_upscale``), the seam pass (``seam_blend``) and Flux (``flux_upscale``). Each keeps its own scripts
and settings; this is the check / install once / run-and-check part they all did their own way.
"""

from __future__ import annotations

from typing import Callable

from .pod_upscale import PodError, Remote, _tail


class PodTool:
    """``check_sh`` prints ``ready`` when the tool is installed; ``setup_sh`` installs it and prints
    ``ready`` at the end (a string, or a function of the secret the install needs)."""

    def __init__(self, name: str, check_sh: str, setup_sh: str | Callable[[str | None], str], *,
                 ready: str = "READY", install_label: str = "", setup_timeout: float = 3600,
                 needs_secret: str = "", scrub: Callable[[str, str | None], str] | None = None) -> None:
        self.name = name
        self.check_sh = check_sh
        self.setup_sh = setup_sh
        self.ready_word = ready
        self.install_label = install_label or f"Installing {name} on the pod"
        self.setup_timeout = setup_timeout
        self.needs_secret = needs_secret  # the error when the install needs a secret that was not given
        self.scrub = scrub or (lambda text, secret: text.replace(secret, "[secret]") if secret else text)

    def _said(self, text: str) -> str:
        return self.name[:1].upper() + self.name[1:] + text

    def is_ready(self, remote: Remote) -> bool:
        return self.ready_word in remote.run(self.check_sh, timeout=60).split()

    def prepare(self, remote: Remote, label=None, secret: str | None = None) -> str:
        """Install once: nothing when the check says it is there. A secret never shows in an error."""
        if label:
            label(f"Checking {self.name} on the pod")
        if self.is_ready(remote):
            return self._said(" is already on the pod.")
        if self.needs_secret and not secret:
            raise ValueError(self.needs_secret)
        if label:
            label(self.install_label)
        script = self.setup_sh(secret) if callable(self.setup_sh) else self.setup_sh
        try:
            done = remote.run(script, timeout=self.setup_timeout)
        except PodError as exc:
            raise PodError(self.scrub(str(exc), secret)) from None
        if self.ready_word not in done.split():
            raise PodError(self.scrub(_tail(done), secret) or f"the {self.name} install did not finish")
        return self._said(" is installed on the pod.")

    @staticmethod
    def run(remote: Remote, script: str, ok_word: str, timeout: float, what: str) -> str:
        """Run a step and require ``ok_word`` in its output; otherwise the output's tail is the error."""
        out = remote.run(script, timeout=timeout)
        if ok_word not in out:
            raise PodError(_tail(out) or f"{what} did not finish")
        return out
