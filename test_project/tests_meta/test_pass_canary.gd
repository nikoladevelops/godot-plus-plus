extends ExtensionTest
## Runner self-test only: MUST pass. Proves the harness can report green at
## all (a GUT that fails to load turns every canary red, which the failure
## canaries alone would mistake for "detection works").

func test_passes() -> void:
	assert_eq(1 + 1, 2)
