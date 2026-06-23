const path = require("path");
const fs = require("fs");
const webpack = require("webpack");
const HtmlWebpackPlugin = require("html-webpack-plugin");
const CopyWebpackPlugin = require("copy-webpack-plugin");
const dotenv = require("dotenv");

module.exports = (env, argv) => {
  const isProduction = argv.mode === "production";

  // Load environment from .env file if present (gitignored).
  const envFromFile = dotenv.config({ path: path.join(__dirname, ".env") }).parsed || {};
  // Allow CLI / shell env to override file values.
  const apiBase =
    process.env.API_BASE || envFromFile.API_BASE || "http://localhost:8000";

  return {
    entry: {
      taskpane: "./src/taskpane/index.tsx",
    },
    output: {
      path: path.resolve(__dirname, "dist"),
      filename: "[name].[contenthash:8].js",
      clean: true,
    },
    resolve: {
      extensions: [".ts", ".tsx", ".js", ".jsx"],
    },
    module: {
      rules: [
        {
          test: /\.tsx?$/,
          use: "ts-loader",
          exclude: /node_modules/,
        },
        {
          test: /\.css$/,
          use: ["style-loader", "css-loader"],
        },
      ],
    },
    plugins: [
      new webpack.DefinePlugin({
        __API_BASE__: JSON.stringify(apiBase),
      }),
      new HtmlWebpackPlugin({
        template: "./src/taskpane/taskpane.html",
        filename: "taskpane.html",
        chunks: ["taskpane"],
      }),
      new CopyWebpackPlugin({
        patterns: [{ from: "src/assets", to: "assets" }],
      }),
    ],
    devServer: {
      port: 3000,
      server: {
        type: "https",
        options: {
          key: fs.readFileSync(path.join(require("os").homedir(), ".office-addin-dev-certs", "localhost.key")),
          cert: fs.readFileSync(path.join(require("os").homedir(), ".office-addin-dev-certs", "localhost.crt")),
          ca: fs.readFileSync(path.join(require("os").homedir(), ".office-addin-dev-certs", "ca.crt")),
        },
      },
      headers: {
        "Access-Control-Allow-Origin": "*",
      },
      hot: true,
    },
    devtool: isProduction ? "source-map" : "eval-source-map",
  };
};
