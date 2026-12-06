/* Atalhos do modo músico: seta direita ou espaço avança, seta esquerda volta. */
(function () {
  "use strict";

  var avancar = document.getElementById("form-avancar");
  var voltar = document.getElementById("form-voltar");
  if (!avancar || !voltar) {
    return;
  }

  var enviando = false;

  function enviar(form) {
    var botao = form.querySelector("button");
    if (enviando || (botao && botao.disabled)) {
      return;
    }
    enviando = true; // evita pular partes com tecla segurada
    form.requestSubmit();
  }

  [avancar, voltar].forEach(function (form) {
    form.addEventListener("submit", function () {
      enviando = true;
    });
  });

  document.addEventListener("keydown", function (evento) {
    if (evento.altKey || evento.ctrlKey || evento.metaKey || evento.shiftKey || evento.repeat) {
      return;
    }
    var alvo = evento.target;
    var tag = alvo && alvo.tagName ? alvo.tagName.toUpperCase() : "";
    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || (alvo && alvo.isContentEditable)) {
      return;
    }

    if (evento.key === "ArrowRight" || evento.key === " ") {
      // Espaço em botão ou link focado mantém o comportamento nativo.
      if (evento.key === " " && (tag === "BUTTON" || tag === "A")) {
        return;
      }
      evento.preventDefault();
      enviar(avancar);
    } else if (evento.key === "ArrowLeft") {
      evento.preventDefault();
      enviar(voltar);
    }
  });
})();
