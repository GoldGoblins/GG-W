"use strict";
(() => {
  const element = id => document.getElementById(id);
  const packet = element("packet"), address = element("wallet-address");
  const button = element("verify"), result = document.querySelector(".result");
  let trust = null, worker = null, timeout = null;
  const byteLength = value => new TextEncoder().encode(value).length;
  const errors = {
    GG_PROOF_PIN_MISMATCH: "Beviset matchar inte det valda nätet eller den valda adressen.",
    GG_PROOF_WALLET_ADDRESS: "Ange 0x följt av 64 gemena hextecken.",
    GG_PROOF_LIMIT: "Bevispaketet överskrider 256 KiB.",
    GG_PROOF_TIMEOUT: "Kontrollen tog mer än 3 sekunder och avbröts.",
    GG_PROOF_INVALID: "Bevispaketet kunde inte verifieras."
  };
  function detail(label, value) {
    const dt = document.createElement("dt"), dd = document.createElement("dd");
    dt.textContent = label; dd.textContent = String(value); element("result-details").append(dt, dd);
  }
  function endVerification() {
    if (timeout) clearTimeout(timeout);
    if (worker) worker.terminate();
    worker = null; timeout = null; button.disabled = !trust;
  }
  function resetResult() {
    endVerification();
    result.className = "result"; element("result-details").replaceChildren();
    element("result-title").textContent = "Inget bevis har kontrollerats.";
    element("result-status").textContent = "Väntar på bevispaket";
    element("elapsed").textContent = "";
  }
  function finish(value, started) {
    endVerification();
    element("elapsed").textContent = Math.round(performance.now() - started) + " ms · lokal kontroll";
    element("result-details").replaceChildren();
    const good = value && value.verified === true;
    const account = good && value.verified_account;
    const absent = account && account.exists === false;
    result.className = "result " + (absent ? "absent" : good ? "good" : "bad");
    element("result-status").textContent = absent ? "Bevisad frånvaro" : good ? "Godkänd" : "Avvisad";
    element("result-title").textContent = good
      ? (absent ? "Wallet saknas vid höjd " : "Certifierat bevis vid höjd ") + value.state_height
      : (errors[value && value.error] || errors.GG_PROOF_INVALID);
    if (good) {
      if (account) {
        if (!absent) {
          const atomic = String(account.balance_atomic).padStart(account.decimals + 1, "0");
          const integer = account.decimals ? atomic.slice(0, -account.decimals) : atomic;
          const whole = integer.replace(/\B(?=(\d{3})+(?!\d))/g, " ");
          const fraction = account.decimals ? atomic.slice(-account.decimals).replace(/0+$/, "") : "";
          detail("Certifierat saldo", whole + (fraction ? "." + fraction : "") + " " + account.symbol);
        }
        detail("Konto", account.exists === undefined ? account.address : "0x" + account.address);
      }
      const holder = value.verified_holder;
      if (holder?.kind === "accrual") detail("Upplupen utdelning", holder.amount_atomic + " atomer");
      if (holder?.kind === "credit") {
        detail("Certifierad utdelningsinsättning", holder.amount_atomic + " atomer");
        detail("Avgift för utdelningsanspråket", holder.fee_atomic + " atomer");
        detail("Utdelningens certifierade höjd", holder.height);
      }
      detail("Saldobild / certifikat", value.state_height + " / " + value.certificate_height);
      const weighted = typeof value.voting_power_total === "string" && typeof value.quorum_voting_power_required === "string";
      detail("Kvorum", weighted ? value.quorum_voting_power_required + " av " + value.voting_power_total + " röster · " + value.validator_count + " validatorer" : value.quorum_required + " av " + value.validator_count + " validatorer");
      detail("Tillståndsrot", value.state_root);
      detail("Kontobevis", value.account_proof_verified || value.financial_account_verified ? "Verifierat" : "Ingår inte i paketet");
      detail("Transaktionsbevis", value.financial_receipt_verified ? "SDK-certifierat betalningskvitto" : value.transaction_inclusion_verified ? "Verifierat" : "Ingår inte i paketet");
      if (value.financial_receipt_verified && value.financial_receipt) detail("Betalningsutfall", value.financial_receipt.outcome);
      if (value.financial_block_verified && value.financial_block) {
        detail("Blockskapare", value.financial_block.creator.key);
        if (value.financial_block.creator.worker_key) detail("Arbetare", value.financial_block.creator.worker_key);
      }
      detail("Exekvering", value.execution_status_verified ? "Verifierad från certifierat föregående tillstånd" : "Ingår inte i paketet");
      if (Number.isFinite(value.wasm_linear_memory_bytes)) detail("WASM linjärt minne", (value.wasm_linear_memory_bytes / 1048576).toFixed(1) + " MiB under kontrollen");
    }
  }
  packet.addEventListener("input", () => {
    const length = byteLength(packet.value);
    element("packet-size").textContent = (length / 1024).toFixed(1) + " / 256 KiB";
    resetResult();
  });
  address.addEventListener("input", resetResult);
  element("clear").addEventListener("click", () => {
    if (!address.readOnly) address.value = "";
    packet.value = ""; packet.dispatchEvent(new Event("input"));
  });
  button.addEventListener("click", () => {
    if (!trust || worker) return;
    const started = performance.now();
    if (!packet.value || byteLength(packet.value) > 262144) { finish({ verified: false, error: "GG_PROOF_LIMIT" }, started); return; }
    let request;
    try { request = GGProofPolicy.pinWallet(trust, address.value.trim()); }
    catch (error) { finish({ verified: false, error: GGProofPolicy.publicError(error) }, started); return; }
    button.disabled = true; element("result-status").textContent = "Kontrollerar…";
    const current = new Worker("/verify-worker.js");
    worker = current;
    const settle = value => { if (worker === current) finish(value, started); };
    timeout = setTimeout(() => settle({ verified: false, error: "GG_PROOF_TIMEOUT" }), 3000);
    current.onmessage = event => settle(event.data);
    current.onerror = () => settle({ verified: false, error: "GG_PROOF_INVALID" });
    current.postMessage({ packet: packet.value, trust: request });
  });
  fetch("/trust.json", { cache: "no-store", credentials: "omit" }).then(async response => {
    if (!response.ok) throw new Error("unavailable");
    const raw = await response.text();
    if (byteLength(raw) > 98304) throw new Error("invalid");
    const pinned = JSON.parse(raw);
    if (!pinned.genesis || typeof pinned.genesis_hash !== "string") throw new Error("invalid");
    trust = Object.freeze(pinned);
    if (pinned.expected_financial_account !== undefined) {
      address.value = "0x" + pinned.expected_financial_account;
      address.readOnly = true;
    }
    element("chain").textContent = pinned.genesis.chain_id;
    element("network-symbol").textContent = pinned.genesis.symbol;
    const committee = pinned.genesis.protocol && pinned.genesis.protocol.committee;
    element("validator-trust").textContent = committee ? "Genesis: " + committee.members.length + " validatorer · ändringar kräver föregående kvorum" : "4 validatorer · 3 krävs";
    element("quorum-explanation").textContent = committee ? "Mer än två tredjedelar av certifierad rösträtt" : "Minst 3 av 4 signaturer";
    element("connection").textContent = "Lokal förankring låst";
    element("artifact").textContent = "Verifieraren: " + (pinned.verifier_wasm_bytes / 1048576).toFixed(2) + " MiB. Laddas vid kontroll; arbetaren avslutas efteråt.";
    button.disabled = false;
    if (pinned.proof_available === true && !packet.value) {
      try {
        const response = await fetch("/proof.json", { cache: "no-store", credentials: "omit" });
        if (!response.ok) return;
        const raw = await response.text();
        if (packet.value) return;
        GGProofPolicy.pinPacket(raw, pinned);
        packet.value = raw;
        packet.dispatchEvent(new Event("input"));
      } catch {
        // A failed prefill leaves the public input available.
      }
    }
  }).catch(() => {
    element("connection").textContent = "Förankring saknas";
    element("result-title").textContent = "Öppna en ny certifikatkontroll från GG.";
  });
  window.addEventListener("pagehide", () => { if (worker) worker.terminate(); if (timeout) clearTimeout(timeout); });
})();
