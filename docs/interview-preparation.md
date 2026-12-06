# QuantMesh interview preparation

## 30-second introduction

I built QuantMesh to compare constrained portfolio allocations on historical data. It separates training from holdout evaluation, reports costs and risk, and retrieves cited methodology locally. I implemented seven allocation strategies, a constrained frontier, and a Streamlit dashboard.

## One-minute explanation

QuantMesh begins with aligned daily prices. I estimate annualized returns and a diagonally shrunk covariance from the training period, then fit long-only portfolios in CVXPY. I compare seven strategies and test the selected allocations on later observations. The app includes risk measures such as drawdown and CVaR, supports monthly or quarterly refits, and keeps the equal-weight benchmark comparable. A separate document workflow indexes uploaded PDFs or text and returns cited excerpts without an API key.

## Two-minute explanation

The research question is how portfolio methods trade expected return against risk under the same data and constraints. I use a 70/30 chronological split and apply a 35% cap and 10 basis points in the comparison experiment. CVXPY handles the convex variance and CVaR formulations. For the Sharpe ratio, I rescale weights so estimated excess return is one and solve for the smallest variance. The walk-forward engine calculates weights using only observations through the prior day and uses the drifted old weights to compute turnover. In the eight-stock comparison, minimum variance delivered 12.74% volatility versus 20.01% for equal weight, with a lower holdout CAGR. The research stage cites real excerpts. Risk, optimization and execution are deterministic and execution is simulated. The primary ETF test still needs authorized market-data access, and the historical comparison is subject to retrospective selection.

**Hinglish summary.** Pehle past prices se weights fit karte hain. Phir future returns ko sirf evaluation ke liye use karte hain. Har rebalance mein transaction cost aur weight drift count hote hain. Research panel source ka actual text aur page dikhata hai.

## CV project description

**QuantMesh | Portfolio Optimization and Multi-Agent Research** · Python, Streamlit, CVXPY, FAISS

Built a nine-page Streamlit research dashboard with seven portfolio strategies, a 44-point constrained efficient frontier, transaction-cost-aware walk-forward backtesting and cited PDF/text retrieval. On an eight-stock historical holdout, minimum variance recorded 12.74% annualized volatility versus 20.01% for equal-weight buy-and-hold, with CAGR of 9.43% versus 27.51%.

[Live demo](https://quantmesh-portfolio-optimizer-using-multi-agent-rag-7ujd3x7e8m.streamlit.app/) · [Results and methodology](research-expansion.md)

### Alternate CV bullets

- Built a Streamlit quantitative research dashboard with seven portfolio strategies, a 44-point constrained efficient frontier, and monthly/quarterly walk-forward evaluation.
- On a named eight-stock chronological holdout, minimum variance reduced realized annualized volatility from 20.01% to 12.74% versus equal-weight buy-and-hold, with lower realized CAGR.
- Implemented a four-stage analytical workflow with TF-IDF/FAISS document retrieval, PDF page citations, deterministic risk calculations, and simulated allocations.

## Project and data

1. **What does QuantMesh do?** It fits constrained allocations, evaluates them on later returns, and surfaces risk metrics, trade simulations and source passages.

2. **What is the intended ETF benchmark?** SPY, QQQ, IWM, EFA, EEM, GLD, TLT and VNQ, requested as aligned Yahoo adjusted closes for 2015–2024.

3. **Which benchmark was executed?** The pinned eight-stock PyPortfolioOpt comparison, with 2,518 complete sessions from 2008-01-02 to 2017-12-29.

4. **Why use adjusted prices?** Splits and distributions change the interpretation of price moves. An adjusted series can prevent artificial returns when the provider documents its convention.

5. **How are missing prices handled?** The benchmark rejects incomplete market observations. Filling a missing price can silently create an artificial zero return.

6. **Why align by trading date?** Covariance only has a useful contemporaneous interpretation when return rows refer to the same holding interval.

7. **What makes the comparison reproducible?** A pinned source commit, verified source hash, declared column order, exact dates, fixed settings and executable scripts.

8. **What is survivorship bias?** Choosing assets that are observable or successful today can exclude failures and change historical conclusions.

9. **Why are the test fixtures synthetic?** Deterministic fixtures isolate correctness properties. Reported comparison metrics use observed historical prices.

10. **What is the CSV format?** Date is the first column. Each remaining column names an asset and contains finite positive daily prices.

## Returns and covariance

11. **How is a daily simple return calculated?** Divide today's price by the previous aligned price and subtract one.

12. **Why use simple returns in allocation?** A fixed starting weight gives a linear weighted sum of simple asset returns for that holding period.

13. **How do annualized return and CAGR differ?** Annualized arithmetic return scales the sample daily average. CAGR compounds realized wealth and incorporates volatility drag.

14. **How do you derive portfolio variance?** Since the portfolio return is w transpose r, bilinearity gives Var(w transpose r) = w transpose Sigma w.

15. **What is sample covariance?** Sum the paired deviations from their means and divide by n minus one.

16. **Why annualize covariance by 252?** It approximates the covariance of a sum of 252 daily increments under stable covariance and negligible serial dependence.

17. **Why annualize volatility by square root of 252?** Standard deviation is the square root of variance, so it scales with the square root of the time factor.

18. **What is diagonal shrinkage?** Blend the sample matrix with its own diagonal to dampen noisy estimated cross-asset covariances.

19. **How is correlation related to covariance?** Divide covariance by the product of the two assets' standard deviations.

20. **Why add a diagonal ridge?** A small positive ridge stabilizes low-rank numerical covariance estimates and gives a strictly positive risk floor.

## Optimization

21. **How is equal weight formed?** Assign each asset 1/n and check it is compatible with the cap.

22. **How is minimum variance formulated?** Minimize w transpose Sigma w with a unit budget, long-only bounds and any target constraints.

23. **What does mean-variance risk aversion do?** A larger gamma puts greater weight on the variance penalty relative to expected return.

24. **How is maximum expected return solved?** Maximize the linear expression mu transpose w over the budget and allocation bounds.

25. **How do you formulate minimum CVaR?** Minimize a threshold plus average positive scenario loss above that threshold, scaled by the tail probability.

26. **How does the Sharpe reformulation work?** For positive attainable excess return, rescale the portfolio to unit excess return, minimize variance in the scaled space, then normalize the weights.

27. **What if positive excess return is unattainable?** The supported default long-only case falls back to SLSQP as a local solve. The positive-excess-return convex reformulation does not apply.

28. **How do you handle infeasibility?** Validate obvious caps before solving, expose solver status, and check the resulting budget, cap, target and turnover.

29. **What makes the variance program convex?** A positive semidefinite covariance gives a convex quadratic objective and the portfolio bounds define a convex feasible set.

30. **What are the KKT conditions here?** Primal feasibility, nonnegative inequality multipliers, zero Lagrangian gradient, and complementary slackness.

## Frontier and portfolio constraints

31. **What is the efficient frontier?** It is the set of minimum-risk feasible portfolios for progressively higher expected returns above the global minimum-variance point.

32. **Why plot volatility instead of variance?** Volatility is in return units and easier to interpret. Its square root is monotonic so it preserves risk ordering.

33. **How are 44 points chosen?** Use evenly spaced feasible return targets between the global minimum-variance and maximum-return solutions.

34. **Why might the frontier collapse?** If the cap forces a single allocation, or expected returns coincide, there is no range of efficient expected returns to trace.

35. **Why can n times cap below one be infeasible?** Even assigning the maximum to every asset would leave the portfolio underinvested.

36. **What is gross leverage?** Sum the absolute long and short weights. A 120% long book and 20% short book has 140% gross leverage.

37. **What is risk parity?** It allocates risk contributions rather than capital equally. Binding constraints can prevent exact parity.

38. **How do you calculate component risk?** Multiply the portfolio weight by its marginal volatility, where marginal volatility is the asset's covariance with the portfolio divided by portfolio volatility.

39. **What is concentration?** The HHI sums squared weights. For a fully invested long-only portfolio, its inverse is an effective asset count.

40. **Why compare CLARABEL with SLSQP?** Two independently formulated numerical methods help identify solver and model differences when applied to the same convex objective.

## Risk

41. **What does Sharpe measure?** Arithmetic annualized return above the configured risk-free rate, divided by annualized volatility.

42. **What does Sortino measure?** Excess return over a minimum acceptable return divided by downside deviation relative to that hurdle.

43. **What is a maximum drawdown?** The largest percentage fall from a running wealth peak, reported here as a negative return.

44. **What is the Calmar ratio?** CAGR divided by the absolute maximum drawdown. A zero drawdown makes the ratio undefined.

45. **How do you explain VaR in Hinglish?** 95% historical VaR ek daily cutoff hai: sample ke roughly 5% returns isse bhi kharab the.

46. **How do you explain CVaR in Hinglish?** CVaR worst tail ke returns ka average hai. VaR cutoff batata hai, CVaR us tail ki severity.

47. **What does parametric VaR assume?** The implemented calculation assumes daily returns are approximately normal with estimated mean and sample variance.

48. **How is beta calculated?** Use the sample covariance with the benchmark divided by benchmark variance on synchronized return dates.

49. **What does a rolling Sharpe chart show?** A time series of annualized Sharpe estimates computed independently from each trailing 21-session interval.

50. **What does a one-asset stress scenario show?** Multiply that asset's shock by its current target weight. This static calculation does not model spillovers.

## Backtesting

51. **What is the chronological split?** Use the first 70% of aligned returns for initial training and later returns for the comparative holdout.

52. **What is walk-forward optimization?** Refit on a trailing historical window before each rebalance, then measure performance on the next returns.

53. **When does a trade use estimated weights?** Targets are calculated from data through the prior session before the current session's realized return.

54. **How do weights drift?** Each position grows with its own asset return. Divide each ending position by total portfolio wealth.

55. **How is one-way turnover defined?** After initial funding, it is half the L1 distance between the drifted weights and the new fully invested target.

56. **How are trading costs applied?** A 10 bp cost multiplies one-way turnover and reduces investable wealth before the next return.

57. **What is the buy-and-hold benchmark?** Equal starting weights, the same initial cost, and no subsequent rebalancing.

58. **How is look-ahead bias tested?** Alter prices from the first evaluated date onward and verify the previously calculated trade weights do not change.

59. **Why compare monthly and quarterly?** Rebalancing frequency changes estimation freshness, allocation drift and turnover. A shorter interval need not improve performance.

60. **Which execution assumptions matter?** The model approximates trade timing at the boundary close. It excludes bid-ask dynamics, impact, taxes and financing.

## Statistical research

61. **What does PCA measure here?** It identifies orthogonal directions of variation in centered training returns and reports their variance shares.

62. **How can PCA reveal concentration?** When the first component explains much of the variance, multiple assets may share a dominant source of variation.

63. **What do Dirichlet simulations draw?** Random nonnegative portfolios whose weights sum to one. The simulation illustrates in-sample risk and return.

64. **What does the block bootstrap estimate?** An empirical interval for annualized arithmetic mean return under moving-block resampling.

65. **Why resample blocks?** Contiguous observations retain some short-range dependence that individual resampling discards.

66. **How does covariance sensitivity work?** Repeat the same experiment at different shrinkage strengths and compare output weights and holdout risk.

67. **How is the bootstrap reproducible?** Use a fixed random seed, explicit block length, stated sample dates and a fixed number of draws.

68. **Why avoid choosing with holdout results?** Reusing a holdout to select settings turns it into training information and biases its estimate.

69. **Can the best historical Sharpe be generalized?** A single path and a selected set of assets cannot establish a stable forward advantage.

70. **How should the reported volatility reduction be quoted?** State approximately 36.3% lower volatility for minimum variance versus equal weight on the named 2014–2017 holdout.

## Document retrieval and agents

71. **What are the four stages?** Research retrieves sources, risk computes metrics, optimization solves weights, and execution simulates rebalances.

72. **Are they autonomous agents?** They are explicitly orchestrated application stages. No stage independently chooses or executes actions.

73. **How do PDF citations retain provenance?** Chunks store the uploaded filename and the extracted PDF page number.

74. **What is the embedding model?** Local normalized TF-IDF unigram and bigram vectors represent documents and questions.

75. **Why does FAISS inner product produce cosine scores?** When both vectors have unit L2 norm, their inner product equals cosine similarity.

76. **How are documents chunked?** Split extracted words into 180-word chunks starting every 150 words, retaining page boundaries.

77. **How does the system abstain?** It returns no excerpt when every cosine score falls below the retrieval threshold.

78. **How are generated hallucinations limited?** The new document path displays excerpts directly. The original opt-in LLM path checks source IDs and quoted text.

79. **What happens with an image-only PDF?** The parser reports missing readable text. OCR is outside the supported ingestion workflow.

80. **Does a high score prove a passage answers the query?** Similarity measures lexical overlap. Relevance and answer entailment require human review or a dedicated evaluation.

## Python and testing

81. **Why split optimization from Streamlit?** The pure calculation functions can be tested and reused from scripts, notebooks and the dashboard.

82. **Why ship post-solve checks?** A solver status can indicate numerical inaccuracy. Validate weights and requested constraints independently.

83. **How are tail metrics verified?** The tests use a known ordered sample and compare expected quantiles and tail averages directly.

84. **What do the database tests cover?** They exercise the existing PostgreSQL persistence and authentication paths using a disposable test database.

85. **How do you handle matrix shape?** Input validation enforces a supported asset count, sufficient observations and unique columns before estimating parameters.

86. **Why validate CSV row width?** Pandas can infer an implicit index from malformed fields, which previously let extra columns pass unnoticed.

87. **What does the browser test verify?** Actual upload, navigation, charts, a monthly calculation, a source citation and a PDF download on desktop and mobile.

88. **How is the benchmark source verified?** The loader compares the downloaded bytes with the pinned expected SHA-256 before processing.

89. **How did you verify the notebooks?** The seven notebooks were individually executed with a local Python kernel and saved with their outputs.

90. **How is a guest deployment different from local private mode?** The guest app accepts uploads and runs analysis without account or persistence configuration. Private mode supports an authenticated journal.

## Deployment and communication

91. **Which entrypoint is intended for guests?** public_app.py is the account-free, upload-only dashboard.

92. **Which entrypoint owns private production?** cloud_app.py enforces production multi-user PostgreSQL and uses the established private authentication flow.

93. **Where do private API keys belong?** Use deployment secrets or injected environment variables. Keep them out of repository files and logs.

94. **Why are guest uploads not sent to an LLM?** The guest path uses local extractive retrieval and numerical calculations, which require no external credentials.

95. **How do you verify deployment?** Confirm the actual deployed commit, open the app anonymously, upload test data, and exercise numerical, citation and report workflows.

96. **Why do you separate local and host evidence?** A local Chromium run validates local code. Hosted dependency, routing and configuration can differ.

97. **What deployment evidence is available?** The owner confirmed the hosted URL worked in their browser. Local Chromium covered all nine guest pages. Cloud network policy blocked independent hosted testing.

98. **How should the CV describe the agents?** Describe a four-stage research workflow with deterministic computation and cited local retrieval. Avoid claims of autonomous trading.

99. **What is an honest limitation statement?** The requested ETF data could not be accessed in the environment. The eight-stock study is retrospective and uses the fixture's published prices.

100. **What would you improve next?** Verify the ETF benchmark end-to-end, test across independently chosen periods and compare retrieval against a larger judged document set.
