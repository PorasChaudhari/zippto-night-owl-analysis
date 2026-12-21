# CFO Decision Memo — Zippto Night Owl (00:00–04:00 IST)

**To:** CFO & Leadership Team | **From:** Data Analytics | **Date:** 23 November 2026 | **Subject:** Fix Midnight Delivery, Don't Kill It

## Decision
**Keep Night Owl running in Bengaluru and Mumbai, immediately end free night delivery across all cities, sunset/cap `NIGHT15`, and pilot 4→2 hub-store consolidation in Gurugram and Hyderabad.**

On the surface, the CFO is right: midnight-to-4 AM orders lost **−₹21.52/order (−₹6.32 Lakh over 8 weeks)**. But shutting down nights everywhere would destroy a **margin-positive variable business (+₹48.71/order ex-store; +₹61.99 at the ₹25 delivery fee)**. **84% of losses (−₹5.29L)** come from under-utilized stores in Gurugram and Hyderabad, and **82% of losses (−₹5.19L)** sit inside the free-delivery cohort—whose lift completely vanished by Week 16.

## Three Pieces of Evidence

1. **Unit economics fail on *store density & subsidies*, not core demand.**
   Every night order earns **+₹48.71** before the ₹2,300/store-night fixed cost (**+₹61.99** with Control's ₹25 delivery fee). Break-even density at ₹25 fee is **37.1 orders/store-night**. Bengaluru (**45.0/sn**) and Mumbai (**40.1/sn**) clear break-even comfortably once free delivery ends (projected **+₹11.49/order** and **+₹4.26/order**), whereas Hyderabad (**22.6/sn**, **−₹52.14/ord**) and Gurugram (**23.4/sn**, **−₹50.65/ord**) carry ~₹100/order of fixed store overhead. Meanwhile `NIGHT15` adds **₹59.82** average discount (**−₹13.91** worse CM/order).

2. **Free delivery's +14.85% lift is a dead novelty effect — and it destroyed ₹4.05L of incremental margin.**
   Randomization passed SRM (50.23% FD, p = 0.34), city (p = 0.49), and pre-launch order balance (p = 0.83). Pooled lift was +14.85% (0.7467 vs 0.6501 orders/user, p = 1.6e-10), driven purely by higher order frequency among existing adopters—not new buyer conversion (+0.35 pp, p = 0.38). Worse, **weekly lift decayed linearly at −4.26 pp/week (R² = 0.81, p = 0.0022)**: from **+36.6% in Week 9** down to **−0.03% in Week 16**. Free delivery cut net company CM by **−₹14.16 per assigned user** (p = 8.4e-6).

3. **Night creates real repeat habits *within* night—but zero proven daytime halo.**
   **85.7%** of night buyers (7,687 / 8,968) placed 2+ night orders in 8 weeks (steady-state demand ~**3,413 orders/wk**, 95% PI 3,154–3,672). However, Growth's daytime-habit thesis fails causal testing: post-launch daytime order change is statistically flat for both DiD (**−0.053**, p = 0.089) and randomized ITT (**+0.033**, p = 0.275). Night must stand on its own P&L.

## 8-Week Action Plan & Impact (Illustrative, Post-Novelty)

| Option | Stores | Fee / Promo | Projected 8-Wk CM | CM / Order |
|---|---:|---|---:|---:|
| Status Quo | 16 | 0/25 split + NIGHT15 | **−₹6.32L** | −₹21.52 |
| End free delivery only | 16 | ₹25 flat + NIGHT15 | −₹2.38L | −₹8.10 |
| End FD + drop NIGHT15 | 16 | ₹25 flat, no promo | +₹0.10L | +₹0.36 |
| Exit Gur/Hyd + end FD (fallback) | 8 | ₹25 flat + NIGHT15 | +₹1.54L | +₹8.08 |
| **Recommended: 12 hubs + end FD** | **12** | **₹25 flat + NIGHT15** | **+₹2.78L** | **+₹9.46** |
| Recommended + sunset NIGHT15* | 12 | ₹25 flat, no promo | **+₹5.26L** | **+₹17.91** |

*Immediate Day-1 move: remove free delivery (saves ~₹3.9L/8w with zero observed Week-16 volume loss) and audit midnight refunds (**2.72% vs 1.81% day**, flat across on-time vs late—indicating picking/stockout/unattended-drop issues, not rider speed).*

## Key Risks & Mitigations
- **Hub-consolidation SLA risk:** Halving Gurugram/Hyderabad stores (4→2) lifts projected density to ~42–43/store-night at steady state but widens delivery radius; **pilot 1 city for 4 weeks** and revert/exit if on-time % drops below 70% (currently 80.3% on 15-min SLA).
- **Demand elasticity to ending FD / NIGHT15:** Re-imposing ₹25 on FD users may trim ~0–5% volume given Week-16 convergence; monitor Week 17–20 retention. Sunset `NIGHT15` via A/B holdout before full removal.
- **Hidden refund & cancellation drag:** Deducting 22% gross margin on refunded GMV lowers Night CM by another **₹2.84/order** (to −₹24.36); cancellations are **4.1% night vs 2.5% day**. Add photo-verified doorstep delivery + tighter midnight SKU picking.
