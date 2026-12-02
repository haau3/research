```{=html}
<svg class="diagram" role="img" viewBox="0 0 360 438" aria-labelledby="batch-title batch-desc" xmlns="http://www.w3.org/2000/svg" font-family="inherit">
<title id="batch-title">A batched run, its rounds and its cost</title>
<desc id="batch-desc">First, the answers: every conversation goes in one batch to the model being tested, at half the usual price. The run waits for the batch to come back. Then, the grading: each answer against each criterion, in batches, to the judge, and the run waits again. The log records the tokens each call used; those tokens times each vendor's price on the day give the cost. Inspect's cache serves a call that was made before, and that call is counted once.</desc>
<g fill="none" stroke="currentColor" stroke-opacity="0.35" stroke-width="1.5">
  <rect x="20" y="10" width="320" height="76" rx="8"/>
  <rect x="20" y="132" width="320" height="76" rx="8"/>
  <rect x="20" y="254" width="320" height="76" rx="8"/>
  <rect x="20" y="356" width="320" height="72" rx="8" stroke-dasharray="4 3"/>
</g>
<g stroke="currentColor" stroke-opacity="0.6" stroke-width="1.5" fill="none">
  <path d="M60 86 V128"/>
  <path d="M60 208 V250"/>
  <path d="M180 356 V334"/>
</g>
<g fill="currentColor" fill-opacity="0.6">
  <polygon points="60,132 55,124 65,124"/>
  <polygon points="60,254 55,246 65,246"/>
  <polygon points="180,330 175,338 185,338"/>
</g>
<g fill="currentColor" font-size="13">
  <text x="180" y="33" text-anchor="middle" font-size="14" font-weight="600">First, the answers</text>
  <text x="180" y="53" text-anchor="middle">every conversation, in one batch,</text>
  <text x="180" y="71" text-anchor="middle">to the tested model, at half the price</text>
  <text x="76" y="113">wait for the batch to come back</text>
  <text x="180" y="155" text-anchor="middle" font-size="14" font-weight="600">Then, the grading</text>
  <text x="180" y="175" text-anchor="middle">each answer against each criterion,</text>
  <text x="180" y="193" text-anchor="middle">in batches, to the judge</text>
  <text x="76" y="235">wait again</text>
  <text x="180" y="277" text-anchor="middle" font-size="14" font-weight="600">The log</text>
  <text x="180" y="297" text-anchor="middle">the tokens each call used,</text>
  <text x="180" y="315" text-anchor="middle">× the price that day = the cost</text>
  <text x="180" y="379" text-anchor="middle" font-size="14" font-weight="600">Inspect's cache</text>
  <text x="180" y="399" text-anchor="middle">a call made before is served</text>
  <text x="180" y="417" text-anchor="middle">from the cache, counted once</text>
</g>
</svg>
```
