//! new-case: optional bounded kernels for twinqa.geometry.checks.
//! Keep NumPy operation order. No fast math, FMA, parallel reductions or unsafe code.
#![forbid(unsafe_code)]
use numpy::{
    IntoPyArray, PyArray1, PyReadonlyArray1 as A1, PyReadonlyArray2 as A2, PyUntypedArrayMethods,
};
use pyo3::{exceptions::PyValueError, prelude::*};

type Output<'py> = (
    Bound<'py, PyArray1<i64>>,
    Bound<'py, PyArray1<f64>>,
    Bound<'py, PyArray1<f64>>,
    Bound<'py, PyArray1<i64>>,
);

fn require(ok: bool) -> PyResult<()> {
    if ok {
        Ok(())
    } else {
        Err(PyValueError::new_err("invalid orientation batch"))
    }
}

fn output_buffer<T>(len: usize) -> PyResult<Vec<T>> {
    let mut v = Vec::new();
    v.try_reserve_exact(len)
        .map_err(|_| pyo3::exceptions::PyMemoryError::new_err("orientation output too large"))?;
    Ok(v)
}

fn triangles<'a>(a: &'a A2<'_, f64>, n: usize) -> PyResult<&'a [f64]> {
    require(a.is_c_contiguous() && a.shape() == [n, 3])?;
    Ok(a.as_slice()?)
}

// NumPy chooses the second operand on ties, including oppositely signed zeros.
#[inline]
fn include(y: f64, low: &mut f64, high: &mut f64) {
    if y <= *low || y.is_nan() {
        *low = y;
    }
    if y >= *high || y.is_nan() {
        *high = y;
    }
}

#[pyfunction]
#[allow(clippy::too_many_arguments)]
fn enumerate_bins<'py>(
    py: Python<'py>,
    lo: A1<i64>,
    hi: A1<i64>,
    s: A2<f64>,
    t: A2<f64>,
    origin: f64,
    extent: f64,
    bins: f64,
    grow_s: A1<f64>,
    grow_t: A1<f64>,
    occupied: A1<i64>,
) -> PyResult<Output<'py>> {
    let (lo, hi, occupied) = (lo.as_slice()?, hi.as_slice()?, occupied.as_slice()?);
    let n = lo.len();
    let (s, t) = (triangles(&s, n)?, triangles(&t, n)?);
    let (gs, gt) = (grow_s.as_slice()?, grow_t.as_slice()?);
    require((hi.len() == n || hi.len() == 1) && gs.len() == n && gt.len() == n && bins > 0.)?;
    // _first_back_hits bounds its chunks. Direct calls can use one upper
    // bound for all triangles, just like NumPy's hi - lo + 1.
    let last = |k: usize| if hi.len() == 1 { hi[0] } else { hi[k] };
    let mut total = 0usize;
    for (k, &a) in lo.iter().enumerate() {
        let b = last(k);
        require(a >= 0 && b >= -1 && b < occupied.len() as i64 && a <= b + 1)?;
        total = total
            .checked_add((b + 1 - a) as usize)
            .ok_or_else(|| PyValueError::new_err("orientation row count overflow"))?;
    }
    let mut rows = output_buffer(total)?;
    let mut lower = output_buffer(total)?;
    let mut upper = output_buffer(total)?;
    let mut chosen = output_buffer(total)?;
    for k in 0..n {
        for &row in &occupied[lo[k] as usize..(last(k) + 1) as usize] {
            let left = origin + row as f64 / bins * extent - gs[k];
            let right = origin + (row as f64 + 1.) / bins * extent + gs[k];
            let (mut low, mut high) = (f64::INFINITY, f64::NEG_INFINITY);
            for i in 0..3 {
                let a = 3 * k + i;
                let b = 3 * k + (i + 1) % 3;
                let (x, y) = (s[a], t[a]);
                if left <= x && x <= right {
                    include(y, &mut low, &mut high);
                }
                let dx = s[b] - x;
                if dx == 0. {
                    continue;
                }
                for edge in [left, right] {
                    let f = (edge - x) / dx;
                    if (0.0..=1.0).contains(&f) {
                        include(y + f * (t[b] - y), &mut low, &mut high);
                    }
                }
            }
            rows.push(row);
            lower.push(low - gt[k]);
            upper.push(high + gt[k]);
            chosen.push(k as i64);
        }
    }
    Ok((
        rows.into_pyarray(py),
        lower.into_pyarray(py),
        upper.into_pyarray(py),
        chosen.into_pyarray(py),
    ))
}

#[pyfunction]
#[allow(clippy::too_many_arguments)]
fn pair_hits<'py>(
    py: Python<'py>,
    s: A2<f64>,
    t: A2<f64>,
    depth: A2<f64>,
    dot: A1<f64>,
    ray_s: A1<f64>,
    ray_t: A1<f64>,
    tri_idx: A1<i64>,
    ray_idx: A1<i64>,
    bary: f64,
) -> PyResult<Option<Output<'py>>> {
    let dot = dot.as_slice()?;
    let n = dot.len();
    let (s, t, d) = (triangles(&s, n)?, triangles(&t, n)?, triangles(&depth, n)?);
    let (rs, rt) = (ray_s.as_slice()?, ray_t.as_slice()?);
    let (tri, ray) = (tri_idx.as_slice()?, ray_idx.as_slice()?);
    require(tri.len() == ray.len() && tri.len() <= 131072 && rs.len() == rt.len())?;
    let (mut picked, mut depths, mut dots, mut rays) =
        (Vec::new(), Vec::new(), Vec::new(), Vec::new());
    for (&index, &r) in tri.iter().zip(ray) {
        let (k, j) = (index as usize, r as usize);
        require(k < n && j < rs.len())?;
        let i = k * 3;
        let (ps, pt) = (rs[j] - s[i], rt[j] - t[i]);
        let (x, y) = (s[i + 1] - s[i], t[i + 1] - t[i]);
        let (u, v) = (s[i + 2] - s[i], t[i + 2] - t[i]);
        let (a, b, c) = (x * x + y * y, x * u + y * v, u * u + v * v);
        let (p, q) = (x * ps + y * pt, u * ps + v * pt);
        let den = a * c - b * b;
        if den.abs() <= 1e-20 {
            continue;
        }
        let inv = 1. / den;
        let bu = (c * p - b * q) * inv;
        let bv = (a * q - b * p) * inv;
        if bu >= bary && bv >= bary && bu + bv <= 1. - bary {
            picked.push(index);
            depths.push((1. - bu - bv) * d[i] + bu * d[i + 1] + bv * d[i + 2]);
            dots.push(dot[k]);
            rays.push(r);
        }
    }
    if picked.is_empty() {
        return Ok(None);
    }
    Ok(Some((
        picked.into_pyarray(py),
        depths.into_pyarray(py),
        dots.into_pyarray(py),
        rays.into_pyarray(py),
    )))
}

#[pymodule]
fn _agr_orientation(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(enumerate_bins, m)?)?;
    m.add_function(wrap_pyfunction!(pair_hits, m)?)?;
    Ok(())
}
