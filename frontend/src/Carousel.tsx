"use client"

import React, { useState, useEffect } from "react"
import { motion } from "framer-motion"
import { siteConfig } from "./data"
import { Video } from "lucide-react"

interface SlideItem {
  index: string
  title: string
  bullets: string[]
  image: string
}

const slidesData: SlideItem[] = [
  {
    index: "01",
    title: "Deep Learning & Neural Architectures",
    bullets: [
      "Neurons, activation functions, and weights",
      "Backpropagation and gradient descent updates",
    ],
    image: "https://images.unsplash.com/photo-1507668077129-56e32842fceb?auto=format&fit=crop&q=80&w=400"
  },
  {
    index: "02",
    title: "Transformers & Attention Mechanism",
    bullets: [
      "Self-attention mechanism & scaled dot-products",
      "Positional encoding and multi-head blocks",
    ],
    image: "https://images.unsplash.com/photo-1526374965328-7f61d4dc18c5?auto=format&fit=crop&q=80&w=400"
  },
  {
    index: "03",
    title: "Large Language Models & Generative AI",
    bullets: [
      "Pre-training, fine-tuning, and alignment stages",
      "Reinforcement learning from human feedback (RLHF)",
    ],
    image: "https://images.unsplash.com/photo-1618005182384-a83a8bd57fbe?auto=format&fit=crop&q=80&w=400"
  },
  {
    index: "04",
    title: "Computer Vision & Visual Semantics",
    bullets: [
      "Convolutional nets and spatial feature extraction",
      "Object detection, segmentation, and classification",
    ],
    image: "https://images.unsplash.com/photo-1544256718-3bcf237f3974?auto=format&fit=crop&q=80&w=400"
  },
  {
    index: "05",
    title: "Reinforcement Learning & Policy Control",
    bullets: [
      "Markov decision processes and reward shaping",
      "Q-learning, policy gradients, and actor-critic models",
    ],
    image: "https://images.unsplash.com/photo-1515879218367-8466d910aaa4?auto=format&fit=crop&q=80&w=400"
  },
  {
    index: "06",
    title: "Vector Databases & Semantic Search",
    bullets: [
      "High-dimensional vector embeddings and indexing",
      "Nearest neighbor search (HNSW) and retrieval QA",
    ],
    image: "https://images.unsplash.com/photo-1457369804613-52c61a468e7d?auto=format&fit=crop&q=80&w=400"
  }
]

export function LandingCarousel() {
  const [mounted, setMounted] = useState(false)
  const [angleOffset, setAngleOffset] = useState(0)
  const [radiusX, setRadiusX] = useState(200)
  const [radiusY, setRadiusY] = useState(40)

  useEffect(() => {
    setMounted(true)
  }, [])

  // Listen for window resize to adjust radii responsively
  useEffect(() => {
    const handleResize = () => {
      const w = window.innerWidth
      if (w < 640) {
        setRadiusX(130)
        setRadiusY(20)
      } else if (w < 1024) {
        setRadiusX(170)
        setRadiusY(30)
      } else {
        setRadiusX(200)
        setRadiusY(40)
      }
    }

    handleResize()
    window.addEventListener("resize", handleResize)
    return () => window.removeEventListener("resize", handleResize)
  }, [])

  // Smooth rotation animation loop (runs continuously)
  useEffect(() => {
    const interval = setInterval(() => {
      // +0.35 degrees converted to radians is approx 0.0061
      setAngleOffset((prev) => (prev - 0.0061) % (2 * Math.PI))
    }, 30)

    return () => clearInterval(interval)
  }, [])

  if (!mounted) {
    return <div className="absolute inset-0 pointer-events-none" />
  }

  return (
    <div 
      className="absolute inset-0 flex items-center justify-center pointer-events-none"
      style={{ left: "-30%", top: "-14%", transform: "scale(min(1, calc(100cqw / 930px)))", perspective: "1200px", transformStyle: "preserve-3d" }}
    >
      <div className="relative w-full h-full flex items-center justify-center" style={{ transformStyle: "preserve-3d" }}>
        {slidesData.map((slide, i) => {
          // Calculate angle for each of the 6 cards evenly distributed
          const angle = (i * (2 * Math.PI) / 6) + angleOffset

          // Orbit Math coordinates
          const x = Math.cos(angle) * radiusX
          const y = Math.sin(angle) * radiusY
          const z = Math.sin(angle) * radiusX // z depth from -radiusX to radiusX

          // Normalize depth coordinate z to t range [0, 1]
          // t = 0 is furthest back, t = 1 is closest front
          const t = (z + radiusX) / (2 * radiusX)

          // Map t to dynamic properties: scale, opacity, zIndex
          const scale = 0.65 + t * 0.45 // goes from 0.65 (back) to 1.1 (front)
          const opacity = 0.35 + t * 0.65 // goes from 0.35 (back) to 1.0 (front)
          const zIndex = Math.round(t * 90) + 5 // goes from 5 to 95

          // Dynamic rotateY pivoting cards inward facing the center axis
          // When card is on right (cos(angle) > 0), pivot left.
          // When card is on left (cos(angle) < 0), pivot right.
          const rotateY = Math.cos(angle) * -25

          return (
            <motion.div
              key={slide.index}
              className="absolute w-[180px] sm:w-[210px] h-[160px] sm:h-[180px] rounded-xl border border-white/10 flex flex-col justify-between p-3 select-none pointer-events-auto group"
              style={{
                x,
                y,
                scale,
                opacity,
                zIndex,
                rotateX: -15,
                rotateY,
                transformStyle: "preserve-3d",
                background: "rgba(10, 10, 10, 0.75)",
                backdropFilter: "blur(12px)",
                WebkitBackdropFilter: "blur(12px)",
                boxShadow: "0 20px 40px rgba(0,0,0,0.5)"
              }}
              whileHover={{
                borderColor: "rgba(255, 255, 255, 0.25)",
                boxShadow: "0 25px 50px rgba(0, 242, 254, 0.15)",
                transition: { duration: 0.2 }
              }}
            >
              {/* Header slot */}
              <div>
                <div className="flex justify-between items-center text-[7px] font-mono text-[#D7E2EA]/40 uppercase tracking-wider mb-1">
                  <span>Slide {slide.index}</span>
                  <Video className="w-2.5 h-2.5 text-primary group-hover:animate-pulse" />
                </div>
                <h4 className="text-[10px] font-bold text-white uppercase mb-1 tracking-wide leading-tight line-clamp-2">
                  {slide.title}
                </h4>
                <ul className="space-y-0.5">
                  {slide.bullets.map((bullet, idx) => (
                    <li key={idx} className="text-[7.5px] text-[#D7E2EA]/60 flex items-start gap-1 leading-tight">
                      <span className="text-primary">&bull;</span>
                      <span className="line-clamp-1">{bullet}</span>
                    </li>
                  ))}
                </ul>
              </div>

              {/* Bottom Image slot with zoom on hover */}
              <div className="w-full h-11 sm:h-14 rounded-md overflow-hidden relative border border-white/[0.04] mt-1.5">
                <img
                  src={slide.image}
                  onError={e => {
                    const fallback = siteConfig.assets + "/ppt_slide_mockup.png"
                    if (e.currentTarget.getAttribute("src") !== fallback) e.currentTarget.src = fallback
                  }}
                  alt={slide.title}
                  className="w-full h-full object-cover transition-transform duration-500 ease-out group-hover:scale-110"
                />
                <div className="absolute inset-0 bg-gradient-to-t from-black/40 to-transparent pointer-events-none" />
              </div>
            </motion.div>
          )
        })}
      </div>
    </div>
  )
}
