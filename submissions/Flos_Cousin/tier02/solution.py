"""Tier 2 solution for Flo's Cousin: BB84 key distribution with eavesdropper detection.

Bob measures every incoming qubit in a random basis (Z, or X via a Hadamard),
chosen before Alice reveals her bases. After finish(), he keeps only the qubits
where his basis matched hers (sifting). On a clean link those bits equal
Alice's. An intercept-resend eavesdropper picks the wrong basis half the time
and then disturbs the resent qubit, so about 25% of the sifted bits are wrong.
The public check set exposes that error rate. The clean link's sifted,
non-check bits go to `reconcile` to rebuild the key.

The checker runs this file from the repo root. Keep these imports; they work
there, while the notebook's `import helper` does not.
"""
import numpy as np
from qiskit import QuantumCircuit

from common import load_locked, xor_bytes
from tier02 import helper

SEED = 2026


def measurement_circuit(basis):
    """One-qubit readout: basis 0 measures Z, basis 1 measures X (H, then Z)."""
    qc = QuantumCircuit(1, 1)
    if basis:
        qc.h(0)
    qc.measure(0, 0)
    return qc


def build_circuit():
    """Return the X-basis readout circuit, the largest circuit this tier runs."""
    return measurement_circuit(1)


def receive_link(name, rng):
    """Measure one link once in random bases, then sift against Alice's bases.

    Returns (error_rate_on_check_set, sifted key bits outside the check set,
    reconcile data).
    """
    channel = helper.Channel(name)
    bob_bases = rng.integers(0, 2, channel.n_qubits)       # chosen blind
    circuits = [measurement_circuit(int(b)) for b in bob_bases]
    bob_bits = channel.receive_all(circuits)
    public = channel.finish()

    alice_bases = public["alice_bases"]
    check_bits = public["check_bits"]
    sifted = [i for i in range(channel.n_qubits) if bob_bases[i] == alice_bases[i]]
    checked = [i for i in sifted if i in check_bits]
    errors = sum(bob_bits[i] != check_bits[i] for i in checked)
    error_rate = errors / len(checked)
    key_bits = {i: bob_bits[i] for i in sifted if i not in check_bits}
    print(f"{name}: sifted {len(sifted)}, checked {len(checked)}, "
          f"errors {errors} ({error_rate:.1%}), key bits {len(key_bits)}")
    return error_rate, key_bits, public["reconcile"]


def solve():
    """Measure both links, keep the clean one, reconcile, and decrypt."""
    rng = np.random.default_rng(SEED)
    results = {name: receive_link(name, rng) for name in helper.LINKS}
    clean = min(results, key=lambda name: results[name][0])
    _, key_bits, reconcile_data = results[clean]
    key = helper.reconcile(key_bits, reconcile_data)
    locked = load_locked(2)
    ciphertext = bytes.fromhex(locked["ciphertext_hex"])
    return xor_bytes(ciphertext, key[:len(ciphertext)]).decode("utf-8")


if __name__ == "__main__":
    print(solve())
