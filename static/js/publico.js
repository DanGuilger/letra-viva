/*
 * Modo público: "Acompanhar o telão" (padrão, polling HTMX) ou "Navegar sozinho"
 * (o polling pausa e a pessoa percorre a sequência no próprio aparelho).
 * Tudo acontece no navegador: nada é enviado ao servidor e o encontro não muda.
 */
(function () {
  "use strict";

  var barra = document.getElementById("modo-barra");
  var palcoTelao = document.getElementById("palco-telao");
  var palcoLivre = document.getElementById("palco-livre");
  var dados = document.getElementById("livre-dados");
  if (!barra || !palcoTelao || !palcoLivre || !dados) {
    return;
  }

  var estadoTexto = document.getElementById("modo-estado");
  var titulo = document.getElementById("livre-titulo");
  var letra = document.getElementById("livre-letra");
  var posicao = document.getElementById("livre-posicao");
  var anterior = document.getElementById("livre-anterior");
  var proxima = document.getElementById("livre-proxima");
  var botoesModo = document.querySelectorAll("[data-modo]");
  var itensLista = document.querySelectorAll(".livre-item");

  var louvores = Array.prototype.map.call(dados.querySelectorAll(".livre-louvor"), function (secao) {
    return {
      titulo: secao.getAttribute("data-titulo"),
      partes: Array.prototype.slice.call(secao.querySelectorAll(".livre-parte"))
    };
  });
  if (!louvores.length) {
    return;
  }

  var chave = "letraviva:" + barra.getAttribute("data-codigo");
  var estado = { modo: "telao", louvor: 0, parte: 0 };

  // sessionStorage pode falhar (modo privado, bloqueio de dados): a página segue funcionando.
  function ler(nome) {
    try {
      return window.sessionStorage.getItem(chave + ":" + nome);
    } catch (erro) {
      return null;
    }
  }
  function gravar(nome, valor) {
    try {
      window.sessionStorage.setItem(chave + ":" + nome, valor);
    } catch (erro) {
      /* sem armazenamento: a escolha vale só até recarregar */
    }
  }

  function limitar(valor, maximo) {
    var numero = parseInt(valor, 10);
    if (isNaN(numero) || numero < 0) {
      return 0;
    }
    return Math.min(numero, maximo);
  }

  function posicaoDoTelao() {
    var atual = document.getElementById("letra");
    if (!atual || !atual.hasAttribute("data-louvor")) {
      return null;
    }
    var l = limitar(atual.getAttribute("data-louvor") - 1, louvores.length - 1);
    var p = limitar(atual.getAttribute("data-parte") - 1, louvores[l].partes.length - 1);
    return { louvor: l, parte: p };
  }

  function mostrarParte() {
    var atual = louvores[estado.louvor];
    titulo.textContent = atual.titulo;
    letra.replaceChildren();
    Array.prototype.forEach.call(atual.partes[estado.parte].childNodes, function (no) {
      letra.appendChild(no.cloneNode(true));
    });
    posicao.textContent = "Louvor " + (estado.louvor + 1) + " de " + louvores.length +
      " · Parte " + (estado.parte + 1) + " de " + atual.partes.length;

    var ultimoLouvor = estado.louvor === louvores.length - 1;
    anterior.disabled = estado.louvor === 0 && estado.parte === 0;
    proxima.disabled = ultimoLouvor && estado.parte === atual.partes.length - 1;

    Array.prototype.forEach.call(itensLista, function (botao, indice) {
      if (indice === estado.louvor) {
        botao.setAttribute("aria-current", "true");
      } else {
        botao.removeAttribute("aria-current");
      }
    });
    gravar("posicao", estado.louvor + "," + estado.parte);
  }

  function avancar() {
    var atual = louvores[estado.louvor];
    if (estado.parte + 1 < atual.partes.length) {
      estado.parte += 1;
    } else if (estado.louvor + 1 < louvores.length) {
      estado.louvor += 1;
      estado.parte = 0;
    }
    mostrarParte();
  }

  function voltar() {
    if (estado.parte > 0) {
      estado.parte -= 1;
    } else if (estado.louvor > 0) {
      estado.louvor -= 1;
      estado.parte = louvores[estado.louvor].partes.length - 1;
    }
    mostrarParte();
  }

  function atualizarTelaoAgora() {
    var atual = document.getElementById("letra");
    if (atual && window.htmx && atual.getAttribute("hx-get")) {
      window.htmx.ajax("GET", atual.getAttribute("hx-get"), { target: "#letra", swap: "outerHTML" });
    }
  }

  function definirModo(modo, inicio) {
    var livre = modo === "livre";
    estado.modo = livre ? "livre" : "telao";
    gravar("modo", estado.modo);

    palcoLivre.hidden = !livre;
    palcoTelao.hidden = livre;
    estadoTexto.textContent = livre ? "Navegando sozinho" : "Acompanhando o telão";
    Array.prototype.forEach.call(barra.querySelectorAll("[data-modo]"), function (botao) {
      botao.setAttribute("aria-pressed", botao.getAttribute("data-modo") === estado.modo ? "true" : "false");
    });

    if (livre) {
      var salva = inicio ? (ler("posicao") || "").split(",") : null;
      var doTelao = posicaoDoTelao();
      if (salva && salva.length === 2) {
        estado.louvor = limitar(salva[0], louvores.length - 1);
        estado.parte = limitar(salva[1], louvores[estado.louvor].partes.length - 1);
      } else if (doTelao) {
        estado.louvor = doTelao.louvor;
        estado.parte = doTelao.parte;
      }
      mostrarParte();
    } else if (!inicio) {
      atualizarTelaoAgora();
    }
  }

  // Enquanto a pessoa navega sozinha, o polling do telão não faz requisições.
  document.body.addEventListener("htmx:beforeRequest", function (evento) {
    if (estado.modo === "livre") {
      evento.preventDefault();
    }
  });

  Array.prototype.forEach.call(botoesModo, function (botao) {
    botao.addEventListener("click", function () {
      var modo = botao.getAttribute("data-modo");
      if (modo !== estado.modo) {
        definirModo(modo, false);
        if (modo === "livre") {
          titulo.focus();
        }
      }
    });
  });
  anterior.addEventListener("click", voltar);
  proxima.addEventListener("click", avancar);
  Array.prototype.forEach.call(itensLista, function (botao, indice) {
    botao.addEventListener("click", function () {
      estado.louvor = indice;
      estado.parte = 0;
      mostrarParte();
      titulo.focus();
    });
  });

  document.addEventListener("keydown", function (evento) {
    if (estado.modo !== "livre" || evento.altKey || evento.ctrlKey || evento.metaKey) {
      return;
    }
    if (evento.key === "ArrowRight") {
      evento.preventDefault();
      avancar();
    } else if (evento.key === "ArrowLeft") {
      evento.preventDefault();
      voltar();
    }
  });

  titulo.setAttribute("tabindex", "-1");
  barra.hidden = false;
  definirModo(ler("modo") === "livre" ? "livre" : "telao", true);
})();
