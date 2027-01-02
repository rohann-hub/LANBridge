import { useEffect, useRef } from "react"
import { getInstanceByDom, init, use, graphic } from "echarts/core"
import { LineChart } from "echarts/charts"
import { GridComponent, TooltipComponent } from "echarts/components"
import { CanvasRenderer } from "echarts/renderers"
import { chartData, format, ranges, unit, type Metric, type RangeKey, type Point } from "../lib/metrics"

use([LineChart, GridComponent, TooltipComponent, CanvasRenderer])

type Props = { points: Point[]; end: number; range: RangeKey; metric: Metric; color: string }
export default function Plot({ points, range, end, metric, color }: Props) {
  const el = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const root = el.current!
    const chart = init(root)
    return () => chart.dispose()
  }, [])
  useEffect(() => {
    const root = el.current!
    const chart = getInstanceByDom(root)!
    const draw = () => {
      const css = getComputedStyle(root)
      const data = chartData(points, range, metric)
      const duration = ranges[range].hours * 3600000
      const time = new Intl.DateTimeFormat(
        undefined,
        duration > 86400000
          ? { day: "numeric", month: "short" }
          : { hour: "2-digit", minute: "2-digit" },
      )
      const compact = root.clientWidth < 520
      chart.setOption(
        {
          animation: false,
          grid: {
            left: 0,
            right: 10,
            bottom: 0,
            top: 8,
            outerBoundsMode: "same",
            outerBoundsContain: "axisLabel",
          },
          textStyle: { fontFamily: "Inter", color: css.getPropertyValue("--muted") },
          tooltip: {
            trigger: "axis",
            renderMode: "richText",
            confine: true,
            valueFormatter: (v: number) => format(v, metric),
          },
          xAxis: {
            type: "time",
            min: Math.min(end - duration, data[0][0]),
            max: end,
            splitNumber: compact ? 3 : 6,
            axisLine: { show: false },
            axisTick: { show: false },
            axisLabel: {
              hideOverlap: true,
              margin: 14,
              formatter: (v: number) => time.format(v),
              color: css.getPropertyValue("--muted"),
            },
          },
          yAxis: {
            type: "value",
            min: 0,
            max: unit(metric) === "%" ? 100 : undefined,
            interval: unit(metric) === "%" ? 25 : undefined,
            splitNumber: 4,
            axisLabel: {
              formatter: (v: number) => format(v, metric),
              color: css.getPropertyValue("--muted"),
            },
            splitLine: { lineStyle: { type: "dashed", color: css.getPropertyValue("--line") } },
          },
          series: [
            {
              type: "line",
              data,
              connectNulls: false,
              showSymbol: true,
              symbol: "circle",
              symbolSize: (_: unknown, params: { dataIndex: number }) => {
                const i = params.dataIndex
                return data.length < 30 ||
                  i === data.length - 1 ||
                  (data[i - 1]?.[1] == null && data[i + 1]?.[1] == null)
                  ? 6
                  : 0
              },
              itemStyle: { color },
              lineStyle: { width: 2.4, color },
              areaStyle: {
                color: new graphic.LinearGradient(0, 0, 0, 1, [
                  { offset: 0, color: color + "55" },
                  { offset: 1, color: color + "03" },
                ]),
              },
            },
          ],
        },
        { notMerge: true },
      )
    }
    draw()
    const resize = new ResizeObserver(() => {
      if (
        (root.clientWidth && root.clientWidth !== chart.getWidth()) ||
        (root.clientHeight && root.clientHeight !== chart.getHeight())
      ) {
        chart.resize()
        draw()
      }
    })
    resize.observe(root)
    const theme = new MutationObserver(draw)
    theme.observe(document.documentElement, { attributeFilter: ["class"] })
    return () => {
      resize.disconnect()
      theme.disconnect()
    }
  }, [points, range, end, metric, color])
  return <div ref={el} className="plot" aria-hidden="true" />
}
