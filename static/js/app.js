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

/* Envio único: o login leva alguns segundos no servidor (hash da senha) e cada
   clique repetido gerava um POST novo, que o servidor processava até o fim.
   Vários deles juntos saturavam a CPU e derrubavam o health check (502). */
(function () {
  "use strict";

  var formularios = document.querySelectorAll("form[data-envio-unico]");

  function liberar(form) {
    delete form.dataset.enviando;
    form.removeAttribute("aria-busy");
    form.querySelectorAll("[data-texto-enviando]").forEach(function (botao) {
      botao.disabled = false;
      if (botao.dataset.textoOriginal) {
        botao.textContent = botao.dataset.textoOriginal;
      }
    });
  }

  formularios.forEach(function (form) {
    form.addEventListener("submit", function (evento) {
      if (form.dataset.enviando) {
        evento.preventDefault();
        return;
      }
      form.dataset.enviando = "1";
      form.setAttribute("aria-busy", "true");
      form.querySelectorAll("[data-texto-enviando]").forEach(function (botao) {
        botao.dataset.textoOriginal = botao.textContent;
        botao.textContent = botao.dataset.textoEnviando;
        botao.disabled = true;
      });
    });
  });

  // Ao voltar pelo histórico (cache do navegador), o formulário volta a aceitar envio.
  window.addEventListener("pageshow", function (evento) {
    if (evento.persisted) {
      formularios.forEach(liberar);
    }
  });
})();
