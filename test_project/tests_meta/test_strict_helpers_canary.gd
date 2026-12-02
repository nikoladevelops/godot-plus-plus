extends ExtensionTest
## Runner self-test only: every precise helper MUST fail when the recorded
## errors do not match. Each test below is expected to FAIL; the runner's
## --self-test counts them. Never part of the normal run.


func test_sequence_missing_error_fails() -> void:
	expect_error_sequence(["this error never happened"])


func test_sequence_extra_error_fails() -> void:
	push_error("canary: first")
	push_error("canary: second")
	expect_error_sequence(["canary: first"])


func test_sequence_wrong_order_fails() -> void:
	push_error("canary: b")
	push_error("canary: a")
	expect_error_sequence(["canary: a", "canary: b"])


func test_containing_is_exact() -> void:
	push_error("canary: dup")
	push_error("canary: dup")
	expect_errors_containing("canary: dup", 1)


func test_no_errors_checkpoint_fails() -> void:
	push_error("canary: stray")
	expect_no_errors()


func test_unclaimed_warning_fails() -> void:
	# A C++ warning (GUT does not classify a GDScript push_warning as one).
	ItemData.new().create_10k_numbers(2, 1)


func test_orphan_fails() -> void:
	Node.new() # never freed, never in the tree
