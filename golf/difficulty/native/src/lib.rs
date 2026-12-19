mod physics;

use std::slice;

#[repr(C)]
pub struct Scatter {
    width: usize,
    height: usize,
    x: f64,
    y: f64,
    penalty: f64,
}

/// Compute the weighted terms for the second pass of the candidate screen.
///
/// # Safety
/// All the buffers must be valid and aligned for the specified lengths.
/// The output buffer may not overlap any input.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn scatter_terms(
    screen: &Scatter,
    values: *const f64,
    sin: *const f64,
    cos: *const f64,
    aim_weights: *const f64,
    aims: usize,
    turns: usize,
    timings: *const [f64; 3],
    count: usize,
    output: *mut f64,
) {
    let (values, sin, cos, aim_weights, timings, output) = unsafe {
        (
            slice::from_raw_parts(values, screen.width * screen.height),
            slice::from_raw_parts(sin, aims * turns),
            slice::from_raw_parts(cos, aims * turns),
            slice::from_raw_parts(aim_weights, turns),
            slice::from_raw_parts(timings, count),
            slice::from_raw_parts_mut(output, aims * turns * count),
        )
    };
    for (rotation, ((&sin, &cos), terms)) in sin
        .iter()
        .zip(cos)
        .zip(output.chunks_exact_mut(count))
        .enumerate()
    {
        let aim_mass = aim_weights[rotation % turns];
        for (&[across, along, mass], term) in timings.iter().zip(terms) {
            let x = (screen.x + along * sin + across * cos).round_ties_even();
            let y = (screen.y - along * cos + across * sin).round_ties_even();
            let score =
                if x >= 0.0 && x < screen.width as f64 && y >= 0.0 && y < screen.height as f64 {
                    values[y as usize * screen.width + x as usize]
                } else {
                    screen.penalty
                };
            *term = score * (aim_mass * mass);
        }
    }
}

#[repr(C)]
pub struct Aim {
    base: usize,
    sin: f32,
    cos: f32,
    near_sin: f64,
    near_cos: f64,
}

#[repr(C)]
pub struct NearRest {
    intent: usize,
    across: f64,
    along: f64,
}

#[repr(C)]
pub struct Screen {
    width: usize,
    height: usize,
    x: f32,
    y: f32,
    penalty: f32,
}

impl Screen {
    fn score(&self, dx: f32, dy: f32, values: &[f32]) -> f32 {
        if dx.is_nan() {
            return f32::INFINITY;
        }
        let x = (self.x + dx).round_ties_even();
        let y = (self.y + dy).round_ties_even();
        if x >= 0.0 && x < self.width as f32 && y >= 0.0 && y < self.height as f32 {
            values[y as usize * self.width + x as usize]
        } else {
            self.penalty
        }
    }
}

/// Score the landing table before the solver groups or races the candidates.
///
/// # Safety
/// All input and output buffers must be aligned and valid for their given lengths.
/// The rests have eight (across, along) pairs per intent and the near rests
/// are sorted by intent. Outputs must not alias each other or any input.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn score_landings(
    screen: &Screen,
    values: *const f32,
    aims: *const Aim,
    aim_count: usize,
    rests: *const [[f32; 2]; 8],
    usable: *const u8,
    count: usize,
    nearby: *const NearRest,
    nearby_count: usize,
    scores: *mut f32,
    chosen: *mut usize,
) {
    let (values, aims, rests, usable, nearby, scores, chosen) = unsafe {
        (
            slice::from_raw_parts(values, screen.width * screen.height),
            slice::from_raw_parts(aims, aim_count),
            slice::from_raw_parts(rests, count),
            slice::from_raw_parts(usable, count),
            slice::from_raw_parts(nearby, nearby_count),
            slice::from_raw_parts_mut(scores, count),
            slice::from_raw_parts_mut(chosen, count),
        )
    };
    let mut near = nearby.iter().peekable();
    for (index, row) in rests.iter().enumerate() {
        let corrected = near.next_if(|r| r.intent == index);
        let mut best = f32::INFINITY;
        let mut best_aim = 0;
        if usable[index] != 0 {
            for (column, aim) in aims.iter().enumerate() {
                let (dx, dy) = if let Some(rest) = corrected {
                    // NumPy casts the on-hole rotation to the landing table's
                    // float32 offsets before adding the start pixel.
                    (
                        (rest.along * aim.near_sin + rest.across * aim.near_cos) as f32,
                        (-rest.along * aim.near_cos + rest.across * aim.near_sin) as f32,
                    )
                } else {
                    let [across, along] = row[aim.base];
                    (
                        along * aim.sin + across * aim.cos,
                        -along * aim.cos + across * aim.sin,
                    )
                };
                let score = screen.score(dx, dy, values);
                if score < best {
                    best = score;
                    best_aim = column;
                }
            }
        }
        scores[index] = best;
        chosen[index] = best_aim;
    }
}

#[repr(C)]
pub struct Action {
    begin: usize,
    end: usize,
    strokes: f64,
    leave: f64,
}

#[repr(C)]
pub struct Edge {
    target: usize,
    probability: f64,
}

/// Perform Gauss-Seidel sweeps in the solver's state order, with fixed values
/// for destinations absent from the graph.
///
/// # Safety
/// All buffers must be aligned, have the given lengths, and have valid
/// indices. The values buffer must not overlap any input.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn sweep_values(
    states: usize,
    offsets: *const usize,
    actions: *const Action,
    edges: *const Edge,
    values: *mut f64,
    value_count: usize,
    sweeps: usize,
    tolerance: f64,
) -> bool {
    let (offsets, actions, edges, values) = unsafe {
        let offsets = slice::from_raw_parts(offsets, states + 1);
        let actions = slice::from_raw_parts(actions, offsets[states]);
        let edges = slice::from_raw_parts(edges, actions.last().map_or(0, |a| a.end));
        let values = slice::from_raw_parts_mut(values, value_count);
        (offsets, actions, edges, values)
    };

    for _ in 0..sweeps {
        let mut change: f64 = 0.0;
        for (state, range) in offsets.windows(2).enumerate() {
            let mut best = f64::INFINITY;
            for action in &actions[range[0]..range[1]] {
                if action.leave <= 0.0 {
                    continue;
                }
                let mut total = action.strokes;
                for edge in &edges[action.begin..action.end] {
                    total += values[edge.target] * edge.probability;
                }
                best = best.min(total / action.leave);
            }
            change = change.max((best - values[state]).abs());
            values[state] = best;
        }
        if change < tolerance {
            return true;
        }
    }
    false
}

#[repr(C)]
pub struct Weight {
    index: usize,
    mass: f64,
}

/// Convolve the putt costs with the aim errors and score each intended press.
///
/// # Safety
/// Buffers must be aligned, have the given lengths, and have valid indices.
/// Output values must not overlap the inputs.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn score_putts(
    costs: *const f64,
    pixels: usize,
    columns: usize,
    aim: *const Weight,
    aim_count: usize,
    intended_aims: usize,
    offsets: *const usize,
    power: *const Weight,
    presses: usize,
    scores: *mut f64,
) {
    const SPEEDS: usize = 3;
    const STOPS: usize = 49;
    let (costs, aim, offsets, power, scores) = unsafe {
        let offsets = slice::from_raw_parts(offsets, SPEEDS * presses + 1);
        (
            slice::from_raw_parts(costs, pixels * SPEEDS * STOPS * columns),
            slice::from_raw_parts(aim, aim_count),
            offsets,
            slice::from_raw_parts(power, offsets[SPEEDS * presses]),
            slice::from_raw_parts_mut(scores, pixels * SPEEDS * presses * intended_aims),
        )
    };
    let mut aimed = vec![0.0; STOPS * intended_aims];
    for (group, (cost, result)) in costs
        .chunks_exact(STOPS * columns)
        .zip(scores.chunks_exact_mut(presses * intended_aims))
        .enumerate()
    {
        aimed.fill(0.0);
        for (cost_row, aimed_row) in cost
            .chunks_exact(columns)
            .zip(aimed.chunks_exact_mut(intended_aims))
        {
            for weight in aim {
                let shifted = &cost_row[weight.index..weight.index + intended_aims];
                for (value, sample) in aimed_row.iter_mut().zip(shifted) {
                    *value += weight.mass * sample;
                }
            }
        }
        let base = (group % SPEEDS) * presses;
        for (i, row) in result.chunks_exact_mut(intended_aims).enumerate() {
            let weights = &power[offsets[base + i]..offsets[base + i + 1]];
            if weights.is_empty() {
                row.fill(f64::INFINITY);
                continue;
            }
            row.fill(0.0);
            for weight in weights {
                let start = weight.index * intended_aims;
                for (value, sample) in row.iter_mut().zip(&aimed[start..start + intended_aims]) {
                    *value += weight.mass * sample;
                }
            }
        }
    }
}
