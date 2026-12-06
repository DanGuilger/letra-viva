/* Comportamentos gerais de acessibilidade. */
(function () {
  "use strict";

  // Leva o foco ao primeiro campo com erro depois de enviar um formulário.
  var primeiroErro = document.querySelector('[aria-invalid="true"]');
  if (primeiroErro) {
    primeiroErro.focus();
    return;
  }

  // Sem erro de campo, um alerta de erro geral recebe o foco para ser lido.
  var alertaErro = document.querySelector(".alerta-erro");
  if (alertaErro) {
    alertaErro.setAttribute("tabindex", "-1");
    alertaErro.focus();
  }
})();
