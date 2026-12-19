package main

import rego.v1

required_finops_tags := {"cost_center", "environment", "workload", "owner", "project"}

deny contains msg if {
	some job_name, job in object.get(object.get(input, "resources", {}), "jobs", {})
	tags := object.get(job, "tags", {})
	missing := required_finops_tags - {k | some k, _ in tags}
	count(missing) > 0
	msg := sprintf("DAB job '%s' is missing mandatory FinOps tags: %v", [job_name, missing])
}

deny contains msg if {
	some pipe_name, pipe in object.get(object.get(input, "resources", {}), "pipelines", {})
	tags := object.get(pipe, "tags", {})
	missing := required_finops_tags - {k | some k, _ in tags}
	count(missing) > 0
	msg := sprintf("DAB pipeline '%s' is missing mandatory FinOps tags: %v", [pipe_name, missing])
}
