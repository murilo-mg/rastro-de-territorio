export default [
  {
    files: ["src/rastro/frontend/*.js"],
    languageOptions: {
      ecmaVersion: "latest",
      sourceType: "script",
      globals: {
        document: "readonly", location: "readonly", history: "readonly",
        URLSearchParams: "readonly", matchMedia: "readonly", setInterval: "readonly", clearInterval: "readonly",
      },
    },
    rules: { "no-undef": "error" },
  },
  {
    files: ["src/rastro/frontend/painel.js"],
    languageOptions: { globals: { RastroModelo: "readonly", RastroCartografia: "readonly", RastroSinais: "readonly", RastroInvestigacao: "readonly", requestAnimationFrame: "readonly", cancelAnimationFrame: "readonly", ResizeObserver: "readonly" } },
  },
  { files: ["src/rastro/frontend/investigacao.js"], languageOptions: { globals: { RastroModelo: "readonly", RastroSinais: "readonly" } } },
  { files: ["src/rastro/frontend/sinais.js"], languageOptions: { globals: { RastroModelo: "readonly" } } },
  {
    files: ["worker.mjs"],
    languageOptions: {
      ecmaVersion: "latest",
      sourceType: "module",
      globals: {
        Request: "readonly", Response: "readonly", Headers: "readonly",
        URL: "readonly", URLSearchParams: "readonly", TextEncoder: "readonly",
        TextDecoder: "readonly", crypto: "readonly", caches: "readonly",
        console: "readonly", fetch: "readonly", setTimeout: "readonly",
      },
    },
    rules: { "no-undef": "error" },
  },
];
