# SPDX-License-Identifier: GPL-3.0-or-later
# The model handed to the solver directly (Handed, record_direct!: --lp and MOSEK) when its columns' index values have
# a gap, as a model with columns that no row uses has after the build (drop_unused! deletes them, the others keep their
# index values): the solution read from the solver is the one JuMP gives for the same model. A column of DemoS_012 (zero at
# the optimum) is deleted to make the gap (DemoS_012 has no unused column), and both are solved with HiGHS.
using Test, JuMP, HiGHS, TimesEq

function handed_gap(file)
    d = TimesEq.load(String(file))
    m = TimesEq.build(d)
    # the column to delete: one that is non-negative and zero at the optimum, so that the model without it has the same
    # optimum; the lowest in the numbering, so that many columns come after the gap
    set_optimizer(m.jump, HiGHS.Optimizer)
    set_silent(m.jump)
    optimize!(m.jump)
    best = nothing
    for var in m.v, (k, x) in var.x
        (JuMP.has_lower_bound(x) && JuMP.lower_bound(x) == 0 && !JuMP.has_upper_bound(x) && value(x) == 0) || continue
        (best === nothing || JuMP.index(x).value < JuMP.index(best[3]).value) && (best = (var, k, x))
    end
    @test best !== nothing
    obj = objective_value(m.jump)
    var, k, x = best
    JuMP.delete(m.jump, x)
    delete!(var.x, k)
    n = JuMP.num_variables(m.jump)
    @test maximum(JuMP.index(y).value for y in JuMP.all_variables(m.jump)) > n      # the gap

    h = TimesEq.Handed(m)
    # as MOSEK is given the model (runcase.jl); JuMP solves through the same, so that both reach the same vertex
    bridged() = (b = MOI.Bridges.full_bridge_optimizer(HiGHS.Optimizer(), Float64); MOI.set(b, MOI.Silent(), true); b)
    o = bridged()
    map = MOI.copy_to(o, JuMP.backend(m.jump))
    MOI.optimize!(o)
    @test MOI.get(o, MOI.TerminationStatus()) == MOI.OPTIMAL
    direct = TimesEq.record_direct!(TimesEq.Solution(d.L), m, h, o, map)

    set_optimizer(m.jump, bridged; add_bridges = false)
    optimize!(m.jump)
    @test termination_status(m.jump) == OPTIMAL
    @test objective_value(m.jump) ≈ obj rtol = 1e-9
    @test MOI.get(o, MOI.ObjectiveValue()) ≈ objective_value(m.jump) rtol = 1e-9
    jump = TimesEq.record!(TimesEq.Solution(d.L), m)

    close_(a, b) = all(i -> (isnan(a[i]) && isnan(b[i])) || isapprox(a[i], b[i]; atol = 1e-6, rtol = 1e-9), 1:4)
    for (what, A, B) in (("columns", direct.vars, jump.vars), ("rows", direct.eqs, jump.eqs))
        @test Set(keys(A)) == Set(keys(B))
        bad = String[]
        for (name, dA) in A
            dB = B[name]
            Set(keys(dA)) == Set(keys(dB)) || (push!(bad, "$name: other keys"); continue)
            for (key, v) in dA
                close_(v, dB[key]) || push!(bad, "$name$key: $v vs $(dB[key])")
            end
        end
        @test (what, first(bad, 5)) == (what, String[])
    end
end

@testset "hand-over with a gap in the column numbering" begin
    handed_gap(first(files))
end
