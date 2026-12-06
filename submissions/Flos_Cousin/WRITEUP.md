# Write-up: Flo's Cousin

> [!NOTE]
> Unofficial hobbyist work, done after the competition closed, with AI assistance from Claude Code (Anthropic). It was not submitted or judged, and it may contain errors. "Checker" results come from running the challenge's own tool locally. See the notice at the top of the [repository README](../../README.md).

All ten tiers are solved. The challenge's own checker (`tools/check_submission.py`, full mode, run locally) reports a hash match, a circuit run, and no flags for every tier. The ten lines read:

> QC-01: Meet at the Oval when the clock reads 6:47
> QC-02: bring 3 buckeyes, a blue pen
> QC-03: Mirror Lake hides a brass key by the northeast rock
> QC-04: Brutus will whistle Carmen Ohio slightly off-key
> QC-05: count the lamps on the Long Walk: there are nineteen
> QC-06: the Thompson Library elevator stops twice on floor 8
> QC-07: ask the night librarian for Folio 1870-Q, not 1870-R
> QC-08: inside is a map of old tunnels under Ohio Stadium
> QC-09: follow it south past Gate 17 to a door painted scarlet
> QC-10: knock four times, shout O-H, and wait for the I-O

## Summary

| Tier | Algorithm | Scored 2Q gates | Depth | Total gates | Active qubits | Shots x circuits |
|---|---|---|---|---|---|---|
| 1 | Bernstein-Vazirani | 143 | 44 | 289 | 25 | 16 x 1 |
| 2 | BB84 with eavesdropper check | 0 | 3 | 3 | 1 | 1 x 2048 |
| 3 | Deutsch-Jozsa (x24) | 7,808 | 8,771 | 19,497 | 7 | 8 x 24 |
| 4 | Simon | 177 | 195 | 441 | 20 | 32 x 1 |
| 5 | Grover, 1 marked key | 8,280 | 6,688 | 21,561 | 21 | 64 x 1 |
| 6 | Grover, about 64 marked keys | 1,880 | 1,798 | 5,710 | 24 | 1,024 x 1 |
| 7 | Phase estimation, semiclassical QFT | 27 | 69 | 274 | 15 | 8 x 1 |
| 8 | Shor order finding, N = 35 | 6,182 | 11,414 | 16,876 | 8 | 32 x 1 |
| 9 | Shor order finding, N = 77 | 17,326 | 33,742 | 47,598 | 9 | 32 x 1 |
| 10 | Shor discrete log, p = 83 | 26,480 | 51,624 | 72,635 | 10 | 64 x 1 |

The metric numbers come from the local checker's report (`flos_dev/checker_reports/03_tiers_1-10_final.md`). For tiers 1, 3, and 4, the supplied oracle sets almost all of the gate count, and it is the same for every team. All seeds are fixed, so every run gives the same result.

### Optimizations that apply to several tiers

| Technique | Tiers | Effect |
|---|---|---|
| Compile in `solve()` to `rz, sx, x, cx` at optimization level 3 | 1, 4 to 10 | The scored circuit is the one sent to Aer. Aer's default compile left extra gates (tier 5: 9,446 down to 9,100 two-qubit gates). Not used on tier 3, where it added depth. |
| Move the key-independent S-box and PERM to the classical side | 5, 6 | The oracle compares the key-dependent mask with a precomputed target. It marks exactly the same keys. |
| Relative-phase Toffolis (3 CX instead of 6) in compute/uncompute pairs | 5, 6 | Oracle down from 540 to 396 two-qubit gates. |
| Reorder commuting gates into parallel layers | 5, 6 | Oracle depth down from 846 to 535. |
| Semiclassical inverse QFT (Griffiths-Niu) | 7 to 10 | Measure one counting qubit at a time and correct with classically controlled phases. Tier 7: 209 down to 27 two-qubit gates. |
| One recycled control qubit (Kitaev) | 8 to 10 | Work register + 1 control (2 for tier 10), so the simulation is small and fast. |
| Reversible synthesis with don't-cares and minimal mixed-polarity controls | 8 to 10 | A multiplier costs 2 to 2.5 times less than plain Miller-Maslov-Dueck synthesis. |
| Idle helper wires for the compiler's MCX ancillas | 5, 6, 8 to 10 | Tier 8: 7,988 down to 6,182 two-qubit gates. Tier 5 depth: 13,704 down to 6,688. |

Dev checks and the before/after measurements are in `flos_dev/` (outside the submission folder).

---

## Tier 1: The Parity Vault

### What the file hid, and how you identified the approach
The file hides a 24-bit string s, and the oracle answers f(x) = s.x mod 2. A linear function that we may query once, where classically each query reveals one parity bit, is the Bernstein-Vazirani problem.

### Why your approach works
The target qubit starts in |->, so the oracle puts a phase (-1)^(s.x) on each x (phase kickback). After H on all inputs, the state is sum_x (-1)^(s.x)|x>, which is H^n|s>. A second H^n returns |s> exactly.

### Circuit diagram with qubit and gate counts
`X(24); H(0..24); oracle; H(0..23); measure 0..23`. There are 25 qubits and one oracle call (`count_oracle_calls` = 1). Our own gates are 1 X and 49 H. After compiling: 143 two-qubit gates, depth 44, 289 gates (almost all from the oracle).

### Measurement result and key extraction
All 16 shots gave `110001111100110101001001`. Classical bit j holds qubit j, so int(bitstring, 2) = s = 13,094,217. The key is `s.to_bytes(3, "big")`.

### Classical cost for comparison
24 queries classically (one per bit). One query quantumly.

| Item | Result |
|---|---|
| Shots / executions | 16 shots, 1 circuit |
| Oracle applications | 1 per shot |
| Measured outcomes | 1 distinct outcome, 16/16 |
| Scored metrics | 143 / 44 / 289 / 25 |
| Classical processing | Read the bitstring, then repeating XOR |

## Tier 2: Two Links

### What the file hid, and how you identified the approach
There were 1,024 qubits per link in random Z/X bases, with an intercept-resend eavesdropper on one link. This is BB84 quantum key distribution.

### Why your approach works
For each qubit, Bob picks a random basis before Alice reveals hers (H then measure for X, plain measure for Z). Sifting keeps only the qubits where the bases match. On a clean link, those bits equal Alice's bits. An intercept-resend attacker guesses the wrong basis half the time, and then Bob's matched-basis bit is random, so about 25% of the sifted bits are wrong. The public check set measures that error rate.

### Circuit diagram with qubit and gate counts
Each circuit is 1 qubit: `measure` (Z) or `H; measure` (X). That is 2,048 circuits, one per qubit per link, each link measured once. The scored circuit has 0 two-qubit gates, depth 3, and 3 gates (H compiles to rz-sx-rz).

### Measurement result and key extraction
| Link | Sifted | Checked | Errors | Error rate |
|---|---|---|---|---|
| link_A | 519 | 132 | 0 | 0.0% |
| link_B | 520 | 132 | 43 | 32.6% |

link_B's 32.6% is about 2 standard deviations above the expected 25% (sigma = sqrt(0.25 x 0.75 / 132), about 3.8%), so it is consistent with intercept-resend, and far from link_A's 0%. link_A is clean. Its 387 sifted bits outside the check set go to `reconcile`. That routine solves the public linear equations over GF(2) and returns the key, which is then XORed with the ciphertext.

### Classical cost for comparison
This is not a hard computational problem. The quantum point is that the eavesdropper cannot copy qubits (no-cloning), so measuring disturbs them, and the disturbance is visible.

## Tier 3: Twenty-Four Seals

### What the file hid, and how you identified the approach
There are 24 oracles, each promised to be constant or balanced on 6 bits, with one query each. This is Deutsch-Jozsa.

### Why your approach works
With the target in |->, the oracle gives phase (-1)^f(x). After H^n, the amplitude of |000000> is the average of the phases: plus or minus 1 if f is constant, 0 if f is balanced. So "all zeros" means constant (key bit 0), and anything else means balanced (key bit 1). This is deterministic.

### Circuit diagram with qubit and gate counts
`X(6); H(0..6); oracle_i; H(0..5); measure 0..5`. Each of the 24 circuits has 7 qubits and one oracle call. The scored circuit is the largest supplied oracle: 7,808 two-qubit gates, depth 8,771, 19,497 gates. Our own gates are 14.

### Measurement result and key extraction
The all-zero counts per oracle (8 shots each) were 0,0,8,8,0,8,0,0,8,8,0,8,0,8,8,8,0,8,8,8,8,8,8,8, so key_bits = `110010110010100010000000`. Every circuit gave either 8/8 or 0/8, never a mix, which agrees with the promise.

### Classical cost for comparison
Classically, a certain answer needs 2^5 + 1 = 33 queries per oracle in the worst case (792 in total). Quantumly, it takes 24.

## Tier 4: The Echo

### What the file hid, and how you identified the approach
f is 2-to-1 with f(x) = f(x XOR s). That is Simon's problem.

### Why your approach works
After H^n, the oracle, and measuring f (or just ignoring it), the input register is (|x> + |x XOR s>)/sqrt(2). H^n then cancels every y with y.s = 1, so each shot returns a random y with y.s = 0 mod 2. Nine independent y values leave a single nonzero solution.

### Circuit diagram with qubit and gate counts
`H(0..9); oracle (20 qubits, output starts in |0>); H(0..9); measure 0..9`. 177 two-qubit gates, depth 195, 441 gates.

### Measurement result and key extraction
32 shots gave 31 distinct y values of rank 9. Our own GF(2) Gaussian elimination (reduced row echelon form, then setting the one free bit to 1) gives s = 792 = `1100011000`. Every measured y satisfies y.s = 0.

### Classical cost for comparison
Classically, about 2^(n/2) = 32 queries are needed to expect a collision. Quantumly, about n = 10 queries, plus an O(n^3) linear solve.

## Tier 5: The Small Safe

### What the file hid, and how you identified the approach
A toy cipher with a 10-bit key, plus known plaintext `QC`. We have an unstructured search with a checkable answer, so we used Grover search with a reversible oracle that we built.

### Why your approach works
The oracle flips the sign of keys that decrypt both known bytes. The diffuser reflects about the uniform superposition. Each round rotates the state by 2 theta toward the marked key, with theta = asin(1/32).

**Oracle design.** Decryption is p = PERM(SBOX(c XOR mask(k, i))). SBOX and PERM do not depend on the key and are bijections. So "decrypts to p" is exactly "mask(k, i) = c XOR SBOX^-1(PERM^-1(p))". We compute that target classically from public data, and the circuit only computes mask(k, i) from the key qubits (CX and Toffoli gates from `mask_gates`, with the key rotated by 3i as a relabeling) and compares. This marks the same keys as a full decryption oracle. We checked that classically for all 1,024 keys, in both the S-box and no-S-box versions.

**Two bytes on 8 scratch wires:** compute byte 0 -> flag ^= AND(scratch) -> uncompute -> compute byte 1 -> phase on AND(scratch, flag) -> uncompute -> recompute byte 0 -> clear flag -> uncompute.

**Rounds:** we took the fewest rounds with at least 90% success, which is 20 rounds (91.9%). The optimum would be 25, but the per-shot target is set in advance, not tuned to the score.

### Circuit diagram with qubit and gate counts
There are 10 key + 8 scratch + 1 flag = 19 working qubits, plus 2 idle helper wires that the compiler uses as MCX ancillas. Scored: 8,280 two-qubit gates, depth 6,688, 21,561 gates.

| Oracle version | Oracle 2Q gates | Oracle depth |
|---|---|---|
| Full decryption with S-box, plain Toffolis | 780 | 1,192 |
| No S-box, plain Toffolis | 540 | 1,035 |
| No S-box, relative-phase Toffolis | 396 | 846 |
| plus parallel scheduling | 396 | 535 |

### Measurement result and key extraction
The most frequent outcome was key 263, in 58 of 64 shots (theory: 91.9%). We decrypt the prefix classically to check it, then decrypt the message.

### Classical cost for comparison
512 trials on average (1,024 in the worst case), against 20 oracle calls. The quadratic speedup only holds when the oracle is cheap compared with a classical trial, and here one oracle call is about 400 two-qubit gates.

## Tier 6: The Bigger Safe

### What the file hid, and how you identified the approach
The same cipher with a 14-bit key, and only the first byte trusted. Grover search with many marked keys.

### Why your approach works
An 8-bit test passes about 1 key in 2^8, so we estimated M = 2^14 / 2^8 = 64 from public data. With M marked keys, theta = asin(sqrt(M/N)) = asin(1/16). The rounds drop to 10 (93.6% success), against 25 for one marked key. If M is off by a factor of 2, the success stays above 50%. Each shot then lands on one of the about 64 passing keys, almost uniformly, so we take 1,024 shots, keep the keys that pass byte 0, decrypt the full message with each, and keep the one whose byte sum matches the public checksum.

### Circuit diagram with qubit and gate counts
14 key + 8 scratch = 22 working qubits, plus 2 helper wires. One compute, one 8-control phase flip, and one uncompute per round, with no flag. Scored: 1,880 two-qubit gates, depth 1,798, 5,710 gates.

### Measurement result and key extraction
135 distinct keys were measured, and 64 of them pass byte 0 (94% of the shots, against 93.6% predicted). A classical check over all keys confirmed exactly 64 marked keys. Exactly one candidate matches the checksum (221).

### Classical cost for comparison
8,192 trials on average, plus the checksum filter. Quantumly: 10 oracle calls per shot, and enough shots to collect all 64 candidates (the coupon-collector estimate is 64 x H_64, about 300; we used 1,024).

## Tier 7: The Hidden Angle

### What the file hid, and how you identified the approach
A gate U with eigenvalue e^(2 pi i phi) and phi = k/2^14. This is quantum phase estimation.

### Why your approach works
A controlled U^(2^j) acting on the eigenstate kicks the phase e^(2 pi i 2^j phi) back onto control j. phi has an exact 14-bit expansion, so the inverse QFT returns k with probability 1.

We build U^(2^j) from the matrix of U by repeated squaring, as one controlled 2x2 gate, which the tier allows. The matrix includes U's global phase, which matters once U is controlled. We never compute U's eigenvalues.

**Semiclassical inverse QFT (Griffiths and Niu 1996):** we measure the counting qubit that holds the lowest bit of k first. For each later qubit, we remove the already-known lower bits with classically controlled phase gates (`if_test`), then apply H and measure. This gives the same outcome distribution as the textbook circuit, but the 91 controlled phases become one-qubit gates.

### Circuit diagram with qubit and gate counts
14 counting qubits + 1 eigenstate qubit = 15. Scored: 27 two-qubit gates, depth 69, 274 gates. The textbook version with a full QFT has 209 / 152 / 532.

### Measurement result and key extraction
All 8 shots gave `11010001000111`, so k = 13,383 and phi = 0.81683...

### Classical cost for comparison
Reading 14 bits of a phase to precision 2^-14 by estimating expectation values would need about 2^28 shots (shot noise falls as 1/sqrt(shots)). Phase estimation needs 1 shot with the U^(2^j) gates.

## Tier 8: The Wrapped Key, N = 35

### What the file hid, and how you identified the approach
Textbook RSA (N = 35, e = 5) wraps the key. Factoring N is order finding, which is Shor's algorithm.

### Why your approach works
For a with gcd(a, N) = 1, the eigenvalues of "multiply by a mod N" are e^(2 pi i s/r). The start state |1> is an equal mix of the eigenstates, so phase estimation returns y with y/2^t close to s/r, and continued fractions recovers r. If r is even and a^(r/2) is not -1 mod N, then gcd(a^(r/2) plus or minus 1, N) gives the factors.

**Counting bits from public data only:** N = pq, so r divides lcm(p-1, q-1) < N/2. Continued fractions is guaranteed when 2^t > r^2, and 2^t >= N^2/4 ensures that. That gives t = 9.

**Controlled multipliers:** we synthesize "multiply by c_j = a^(2^j) mod N" as a reversible circuit of multi-controlled X gates. We use output-side transformation-based synthesis (Miller, Maslov, Dueck 2003), with two additions:
1. Inputs x >= N never occur, so they are don't-cares.
2. Each gate uses the fewest positive or negative controls that leave the already-fixed values alone (a greedy set cover).

We also synthesize multiply-by-c^-1, reverse it, and keep the cheaper of the two. Each controlled multiplier was checked as a Qiskit `Operator`: an exact permutation when the control is 1, and the identity when it is 0. The first multiplication acts on the known state |1>, so it is just CX gates mapping 1 to c. That is declared, and it uses no orbit knowledge.

**One recycled control qubit (Kitaev):** reset, H, controlled multiply, semiclassical phase corrections, H, measure, repeated 9 times. The pipeline was first checked on N = 15, a = 7 (r = 4, factors 3 and 5).

### Circuit diagram with qubit and gate counts
6 work qubits + 1 control + 1 helper wire = 8 active. Scored: 6,182 two-qubit gates, depth 11,414, 16,876 gates.

| Multiplier synthesis | Multiply by 16 mod 35, 2Q gates |
|---|---|
| Plain MMD, controls = all ones | 2,630 |
| Minimal mixed-polarity controls | 1,155 |

### Measurement result and key extraction
32 shots gave 18 distinct outcomes. The top ones were y = 256 (1/2), 85 (1/6), 43 (1/12), 213 (5/12), and 469 (11/12). The smallest denominator, or lcm of two, with 2^r = 1 mod 35 is r = 12. Then 2^6 = 29 mod 35, gcd(28, 35) = 7, and gcd(30, 35) = 5. So phi(N) = 24, d = 5^-1 mod 24 = 5, and k = 23^5 mod 35.

### Classical cost for comparison
Trial division needs at most sqrt(N), about 6 tries. The best classical algorithm, the general number field sieve, is sub-exponential: exp(c (ln N)^(1/3) (ln ln N)^(2/3)). Shor's algorithm is polynomial, O(n^3) gates.

## Tier 9: The Wrapped Key, N = 77

### What the file hid, and how you identified the approach
The same scheme with N = 77 and e = 7.

### Why your approach works
The same pipeline as tier 8 with 7 work qubits. Counting bits: 2^t >= 77^2/4 gives t = 11.

### Circuit diagram with qubit and gate counts
7 work + 1 control + 1 helper = 9 active. Scored: 17,326 two-qubit gates, depth 33,742, 47,598 gates. The full circuit compiles in about 2 s, and `solve()` runs in about 3 s.

### Measurement result and key extraction
32 shots gave 26 distinct outcomes. They include 1/2, 2/3, 3/5, 11/30, 4/5, and 2/15. The lcm of the shot denominators gives r = 30, with 2^30 = 1 mod 77. Then 2^15 = 43 mod 77, gcd(42, 77) = 7, and gcd(44, 77) = 11.

### Classical cost for comparison
The same as tier 8. This modulus is too large for one shot's convergent alone (the denominators were 2, 3, 5, 15, 30). Combining shots with an lcm is part of the standard post-processing.

## Tier 10: The Handshake

### What the file hid, and how you identified the approach
Diffie-Hellman in the order-41 subgroup mod 83. Recovering a from A = g^a is the discrete logarithm problem, which is Shor's two-register algorithm.

### Why your approach works
The eigenstates of "multiply by g" have eigenvalues e^(2 pi i k/q). On the same states, "multiply by A = g^a" has eigenvalue e^(2 pi i a k/q). Estimating both phases on one work register gives y1/2^t close to k/q and y2/2^t close to (ak mod q)/q, for the same random k. Then a = (ak) k^-1 mod q.

**Counting bits:** q = 41 is public, and the nearest outcome rounds to the right integer once 2^t > q, so t = 6 per register.

### Circuit diagram with qubit and gate counts
7 work + 2 controls (one per register, each recycled) + 1 helper = 10 active. 12 controlled multipliers. Scored: 26,480 two-qubit gates, depth 51,624, 72,635 gates.

### Measurement result and key extraction
64 shots gave 50 distinct (y1, y2) pairs. Votes for a: 14 (45 shots), 40 (2), 32 (2), and others with 1 each. One check, 3^14 = 11 mod 83, confirms a = 14. The shared secret is B^a = 49^14 mod 83.

### Classical cost for comparison
Brute force or baby-step giant-step: O(sqrt(q)) = about 7 group operations here, and the best classical methods are sub-exponential for prime fields. Shor's algorithm is polynomial.

## Scaling

| | This challenge | Real target |
|---|---|---|
| RSA modulus | 6 to 7 bits | 2,048 bits |
| Work qubits | 6 to 7 | about 2n to 3n logical qubits, or fewer with recent optimizations |
| Multiplier | Synthesized permutation (cost grows as 2^n) | Arithmetic circuits (adders, windowing), cost about n^2 per multiplier |
| Physical qubits | Simulated | Gidney and Ekera (2019): about 20 million noisy qubits for 8 hours. Gidney (2025): under 1 million qubits in under a week. |

- **Toy versus scalable.** Our multiplier synthesis treats multiply-by-c as a lookup over all 2^n inputs. That is fine at 7 bits and impossible at 2,048. A scalable Shor implementation builds modular multiplication from reversible adders, whose cost grows polynomially in n. Our semiclassical QFT and recycled control qubit do scale. They are what real proposals use.
- **Grover (tiers 5 and 6).** Brute force on AES-128 drops from 2^128 to 2^64 oracle calls, each a deep AES circuit. That is not practical in the near term, and NIST considers AES-128 adequate against quantum attacks for now. Doubling the key length restores the margin.
- **What breaks.** RSA and Diffie-Hellman (tiers 8 to 10) fall to Shor's algorithm. This is why NIST standardized post-quantum algorithms (FIPS 203 ML-KEM, FIPS 204 ML-DSA, FIPS 205 SLH-DSA; 2024).

## Hardware or noise

We did not run on hardware. Discussion:
- **Tier 7** is about 27 two-qubit gates deep, which current hardware can run, but its mid-circuit measurement and feed-forward need dynamic-circuit support (available on IBM hardware).
- **Tiers 5, 6, and 8 to 10** have about 2,000 to 26,000 two-qubit gates. At a 2Q error of about 1e-3, the chance of an error-free run is roughly exp(-0.001 x gates): 15% for tier 6 and almost 0 for tier 10. Error mitigation cannot fix that. These need error correction.
- The answer checks we use (prefix check, checksum, a^r = 1, g^a = A) are noise-tolerant by design: a wrong measurement is rejected, not trusted.
