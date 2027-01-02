// Melhorias de tela. Login e cadastro continuam funcionando sem JavaScript.
const $ = (id) => document.getElementById(id);

const saudacao = $("saudacao");
if (saudacao) {
  const h = new Date().getHours();
  saudacao.textContent = h < 5 ? "Estudando de madrugada?" : h < 12 ? "Bom dia" : h < 18 ? "Boa tarde" : "Boa noite";
}

const nome = $("nome");
if (nome) {
  const atualizarCracha = () => {
    const partes = nome.value.trim().split(/\s+/).filter(Boolean);
    $("cracha-nome").textContent = partes.join(" ") || "Seu nome aqui";
    const ultima = partes.length > 1 ? partes.at(-1)[0] : "";
    $("cracha-iniciais").textContent = partes.length ? (partes[0][0] + ultima).toUpperCase() : "+";
  };
  nome.addEventListener("input", atualizarCracha);
  atualizarCracha();
}

document.querySelectorAll(".ver").forEach((botao) => {
  botao.hidden = false;
  botao.addEventListener("click", () => {
    const campo = $(botao.dataset.alvo);
    const mostrar = campo.type === "password";
    campo.type = mostrar ? "text" : "password";
    botao.textContent = mostrar ? "Ocultar" : "Mostrar";
    botao.setAttribute("aria-pressed", String(mostrar));
  });
});

const senha = $("senha"), forca = $("forca"), confirmacao = $("confirmacao");
if (forca) {
  const conferir = () => {
    const faltam = 12 - senha.value.length;
    forca.value = Math.min(senha.value.length, 12);
    $("forca-texto").textContent = !senha.value ? "Use pelo menos 12 caracteres. Uma frase curta funciona bem."
      : faltam > 0 ? `Faltam ${faltam} caracteres.` : "Tamanho suficiente.";
    $("confere").textContent = !confirmacao.value ? ""
      : confirmacao.value === senha.value ? "As senhas conferem." : "As senhas ainda não conferem.";
  };
  senha.addEventListener("input", conferir);
  confirmacao.addEventListener("input", conferir);
}

document.querySelectorAll('input[type="password"]').forEach((campo) => {
  campo.addEventListener("keyup", (e) => {
    if ($("caps") && e.getModifierState) $("caps").hidden = !e.getModifierState("CapsLock");
  });
});

document.querySelectorAll("form[data-enviando]").forEach((form) => {
  const botao = form.querySelector('[type="submit"]');
  const original = botao.textContent;
  form.addEventListener("submit", () => {
    botao.disabled = true;
    botao.textContent = form.dataset.enviando;
  });
  // Ao voltar pelo navegador, reativa o botão.
  window.addEventListener("pageshow", () => { botao.disabled = false; botao.textContent = original; });
});
